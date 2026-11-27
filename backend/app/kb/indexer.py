from ..audit import log_error
from ..config import get_settings
from ..db import tenant_tx
from .embed import get_embedder
from .extract import chunk_text
from .retriever import get_retriever


def index_document(tenant_id: str, document_id: str) -> None:
    """(Re)build the vector index for one document. Safe to call repeatedly; records failures on the document."""
    try:
        with tenant_tx(tenant_id) as tx:
            doc = tx.one("update kb_documents set status = 'processing', error = null where id = %s returning *", [document_id])
        if not doc:
            return
        if doc["kind"] == "faq":
            chunks = [f"Q: {doc['question']}\nA: {doc['answer']}"]
        else:
            chunks = chunk_text(doc["raw_text"])
        if not chunks:
            raise ValueError("Document has no indexable text")
        if len(chunks) > 2000:
            raise ValueError("Document is too large to index (over 2000 chunks)")
        embedder, retriever = get_embedder(), get_retriever()
        with tenant_tx(tenant_id) as tx:
            retriever.delete(tx, document_id)
            n = retriever.add(tx, document_id, chunks)
            tx.q("update kb_documents set status = 'indexed', chunk_count = %s, embedding_model = %s, indexed_at = now() "
                 "where id = %s", [n, embedder.name, document_id])
            tokens = sum(len(c) for c in chunks) // 4
            tx.q("insert into usage_events (tenant_id, kind, provider, model, input_tokens, cost_usd, simulated) "
                 "values (%s,'embedding',%s,%s,%s,%s,%s)",
                 [tenant_id, "local" if embedder.simulated else "gemini", embedder.name, tokens,
                  0 if embedder.simulated else round(tokens / 1e6 * get_settings().embedding_price_per_m, 6), embedder.simulated])
    except Exception as e:
        try:
            with tenant_tx(tenant_id) as tx:
                tx.q("update kb_documents set status = 'failed', error = %s where id = %s", [str(e)[:500], document_id])
        finally:
            log_error("kb.index", f"Indexing failed for document {document_id}", repr(e), tenant_id)


def upsert_profile_document(tenant_id: str) -> str | None:
    """Keeps a synthetic 'Business profile' document in the index so the agent can answer
    address / phone / timing questions from verified data."""
    with tenant_tx(tenant_id) as tx:
        t = tx.one("select name, profile from tenants where id = %s", [tenant_id])
        cfg = tx.one("select business_description, operating_hours from agent_configs where tenant_id = %s", [tenant_id])
        p = t["profile"] or {}
        hours = "; ".join(f"{d.capitalize()}: {' to '.join(v) if v else 'Closed'}" for d in ("mon", "tue", "wed", "thu", "fri", "sat", "sun") for v in [(cfg["operating_hours"] or {}).get(d)])
        lines = [f"Business name: {t['name']}"]
        for label, key in (("About", "description"), ("Office address", "address"), ("City", "city"),
                           ("Phone number", "phone"), ("Email", "email"), ("Website", "website")):
            if p.get(key):
                lines.append(f"{label}: {p[key]}")
        if cfg["business_description"]:
            lines.append(f"Description: {cfg['business_description']}")
        lines.append(f"Office timings / working hours: {hours}")
        text = "\n".join(lines)
        doc = tx.one("select id from kb_documents where kind = 'text' and filename = '__profile__'")
        if doc:
            tx.q("update kb_documents set raw_text = %s, status = 'pending' where id = %s", [text, doc["id"]])
        else:
            doc = tx.one("insert into kb_documents (tenant_id, kind, title, filename, raw_text) "
                         "values (%s,'text','Business profile','__profile__',%s) returning id", [tenant_id, text])
    index_document(tenant_id, str(doc["id"]))
    return str(doc["id"])

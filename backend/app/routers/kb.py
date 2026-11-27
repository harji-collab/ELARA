from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field

from ..audit import audit
from ..config import get_settings
from ..db import jsonable, tenant_tx
from ..deps import Ctx, require, require_feature, tenant_ctx
from ..kb.embed import get_embedder
from ..kb.extract import ExtractionError, extract_text, validate_upload
from ..kb.indexer import index_document
from ..kb.retriever import get_retriever

router = APIRouter(prefix="/api/kb", tags=["knowledge"])
COLS = "id, kind, title, filename, mime, size_bytes, question, answer, status, error, chunk_count, embedding_model, created_at, indexed_at"


class FaqIn(BaseModel):
    question: str = Field(..., min_length=3, max_length=500)
    answer: str = Field(..., min_length=1, max_length=4000)


class TextIn(BaseModel):
    title: str = Field(..., min_length=2, max_length=160)
    text: str = Field(..., min_length=20, max_length=200_000)


class QueryIn(BaseModel):
    query: str = Field(..., min_length=2, max_length=500)


@router.get("/documents")
def documents(ctx: Ctx = Depends(tenant_ctx)):
    e = get_embedder()
    with tenant_tx(ctx.tenant_id) as tx:
        docs = tx.q(f"select {COLS} from kb_documents order by created_at desc")
    return jsonable({"documents": docs, "embedder": {"name": e.name, "simulated": e.simulated},
                     "uploads_enabled": ctx.feature("knowledge_base"), "max_documents": ctx.plan["max_documents"]})


@router.post("/upload")
async def upload(bg: BackgroundTasks, file: UploadFile = File(...), ctx: Ctx = Depends(require_feature("knowledge_base", "manage_agent"))):
    s = get_settings()
    data = await file.read(s.max_upload_mb * 1024 * 1024 + 1)
    try:
        ext = validate_upload(file.filename or "", data, s.max_upload_mb)
        text = extract_text(ext, data)
    except ExtractionError as e:
        raise HTTPException(422, str(e))
    safe_name = "".join(c for c in (file.filename or "document")[-120:] if c.isalnum() or c in " ._-()") or "document"
    with tenant_tx(ctx.tenant_id) as tx:
        if tx.val("select count(*) from kb_documents where kind = 'file'") >= ctx.plan["max_documents"]:
            raise HTTPException(402, f"Your plan allows {ctx.plan['max_documents']} documents. Delete one or upgrade.")
        doc = tx.one(f"insert into kb_documents (tenant_id, kind, title, filename, mime, size_bytes, raw_text, created_by) "
                     f"values (%s,'file',%s,%s,%s,%s,%s,%s) returning {COLS}",
                     [ctx.tenant_id, safe_name.rsplit(".", 1)[0], safe_name, file.content_type, len(data), text, ctx.user.id])
        audit(tx, "kb.upload", actor=ctx.user.id, target=str(doc["id"]), meta={"filename": safe_name, "bytes": len(data)}, ip=ctx.ip)
    bg.add_task(index_document, ctx.tenant_id, str(doc["id"]))
    return jsonable(doc)


@router.post("/text")
def add_text(body: TextIn, bg: BackgroundTasks, ctx: Ctx = Depends(require_feature("knowledge_base", "manage_agent"))):
    with tenant_tx(ctx.tenant_id) as tx:
        doc = tx.one(f"insert into kb_documents (tenant_id, kind, title, raw_text, created_by) values (%s,'text',%s,%s,%s) returning {COLS}",
                     [ctx.tenant_id, body.title, body.text, ctx.user.id])
    bg.add_task(index_document, ctx.tenant_id, str(doc["id"]))
    return jsonable(doc)


@router.post("/faqs")
def add_faq(body: FaqIn, bg: BackgroundTasks, ctx: Ctx = Depends(require("manage_agent"))):
    with tenant_tx(ctx.tenant_id) as tx:
        if tx.val("select count(*) from kb_documents where kind = 'faq'") >= 300:
            raise HTTPException(409, "FAQ limit (300) reached")
        doc = tx.one(f"insert into kb_documents (tenant_id, kind, title, question, answer, created_by) values (%s,'faq',%s,%s,%s,%s) returning {COLS}",
                     [ctx.tenant_id, f"FAQ: {body.question[:120]}", body.question, body.answer, ctx.user.id])
    bg.add_task(index_document, ctx.tenant_id, str(doc["id"]))
    return jsonable(doc)


@router.put("/faqs/{doc_id}")
def edit_faq(doc_id: str, body: FaqIn, bg: BackgroundTasks, ctx: Ctx = Depends(require("manage_agent"))):
    with tenant_tx(ctx.tenant_id) as tx:
        doc = tx.one(f"update kb_documents set question = %s, answer = %s, title = %s, status = 'pending' where id = %s and kind = 'faq' returning {COLS}",
                     [body.question, body.answer, f"FAQ: {body.question[:120]}", doc_id])
    if not doc:
        raise HTTPException(404, "FAQ not found")
    bg.add_task(index_document, ctx.tenant_id, doc_id)
    return jsonable(doc)


@router.delete("/documents/{doc_id}")
def delete_document(doc_id: str, ctx: Ctx = Depends(require("manage_agent"))):
    with tenant_tx(ctx.tenant_id) as tx:
        doc = tx.one("delete from kb_documents where id = %s and coalesce(filename,'') <> '__profile__' returning id", [doc_id])  # chunks cascade
        if not doc:
            raise HTTPException(404, "Document not found")
        audit(tx, "kb.delete", actor=ctx.user.id, target=doc_id, ip=ctx.ip)
    return {"ok": True}


@router.post("/documents/{doc_id}/reindex")
def reindex(doc_id: str, bg: BackgroundTasks, ctx: Ctx = Depends(require("manage_agent"))):
    with tenant_tx(ctx.tenant_id) as tx:
        if not tx.one("update kb_documents set status = 'pending', error = null where id = %s returning id", [doc_id]):
            raise HTTPException(404, "Document not found")
    bg.add_task(index_document, ctx.tenant_id, doc_id)
    return {"ok": True, "status": "pending"}


@router.post("/search")
def search(body: QueryIn, ctx: Ctx = Depends(tenant_ctx)):
    """Lets the business test what the agent would retrieve for a question."""
    with tenant_tx(ctx.tenant_id) as tx:
        return {"results": [h.dict() for h in get_retriever().search(tx, body.query, k=5)]}

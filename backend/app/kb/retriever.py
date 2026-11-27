"""Retrieval abstraction. PgVectorRetriever is the default; swap in another vector store by
implementing Retriever and returning it from get_retriever()."""
from dataclasses import asdict, dataclass
from typing import Protocol

from ..db import Tx
from .embed import Embedder, get_embedder


@dataclass
class Hit:
    document_id: str
    title: str
    kind: str
    content: str
    score: float

    def dict(self) -> dict:
        return asdict(self)


class Retriever(Protocol):
    def search(self, tx: Tx, query: str, k: int = 4) -> list[Hit]: ...
    def add(self, tx: Tx, document_id: str, chunks: list[str]) -> int: ...
    def delete(self, tx: Tx, document_id: str) -> None: ...


def _vec(v: list[float]) -> str:
    return "[" + ",".join(f"{x:.6f}" for x in v) + "]"


class PgVectorRetriever:
    def __init__(self, embedder: Embedder):
        self.embedder = embedder

    def search(self, tx: Tx, query: str, k: int = 4) -> list[Hit]:
        """tx must be a tenant transaction: RLS restricts the scan to that tenant's chunks,
        and the explicit tenant filter is kept as defence in depth."""
        qv = _vec(self.embedder.embed_query(query[:2000]))
        rows = tx.q(
            "select c.document_id, d.title, d.kind, c.content, 1 - (c.embedding <=> %s::vector) as score "
            "from kb_chunks c join kb_documents d on d.id = c.document_id "
            "where c.tenant_id = %s and d.status = 'indexed' and d.embedding_model = %s "
            "order by c.embedding <=> %s::vector limit %s",
            [qv, tx.tenant_id, self.embedder.name, qv, k])
        return [Hit(str(r["document_id"]), r["title"], r["kind"], r["content"], round(float(r["score"]), 4))
                for r in rows if r["score"] >= self.embedder.min_score]

    def add(self, tx: Tx, document_id: str, chunks: list[str]) -> int:
        vectors = self.embedder.embed_documents(chunks)
        for i, (c, v) in enumerate(zip(chunks, vectors)):
            tx.q("insert into kb_chunks (tenant_id, document_id, idx, content, embedding) values (%s,%s,%s,%s,%s::vector)",
                 [tx.tenant_id, document_id, i, c, _vec(v)])
        return len(chunks)

    def delete(self, tx: Tx, document_id: str) -> None:
        tx.q("delete from kb_chunks where document_id = %s", [document_id])


def get_retriever() -> Retriever:
    return PgVectorRetriever(get_embedder())

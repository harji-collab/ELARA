import io

from app.db import tenant_tx
from app.kb.extract import chunk_text, clean_text

from .conftest import make_business


def upload(acc, name, data, mime="text/plain"):
    return acc.c.post("/api/kb/upload", headers=acc.h, files={"file": (name, io.BytesIO(data), mime)})


def test_chunking_and_cleaning():
    text = clean_text("Line one\r\n\r\n\r\n\r\nLine   two\x00 with  spaces")
    assert text == "Line one\n\nLine two with spaces"
    chunks = chunk_text("\n\n".join(f"Paragraph {i} " + "word " * 60 for i in range(12)), size=900, overlap=150)
    assert len(chunks) > 3 and all(len(c) <= 900 for c in chunks)
    assert chunk_text("x" * 5000, size=900) and all(len(c) <= 900 for c in chunk_text("x" * 5000, size=900))


def test_faq_is_indexed_and_retrieved(biz):
    r = biz.post("/api/kb/faqs", {"question": "Do you offer Vastu consultation?", "answer": "Yes, a free Vastu consultation is included with every booking."})
    assert r.status_code == 200
    doc = next(d for d in biz.get("/api/kb/documents").json()["documents"] if d["id"] == r.json()["id"])
    assert doc["status"] == "indexed" and doc["chunk_count"] == 1
    hits = biz.post("/api/kb/search", {"query": "vastu consultation available?"}).json()["results"]
    assert hits and "Vastu" in hits[0]["content"]
    assert "free Vastu consultation" in biz.reply("Vastu consultation irukka?", phone="+919876510001")   # grounded answer with source
    assert biz.put(f"/api/kb/faqs/{doc['id']}", {"question": "Do you offer Vastu consultation?", "answer": "Vastu consultation costs Rs 2000."}).status_code == 200
    assert "Rs 2000" in biz.reply("Vastu consultation irukka?", phone="+919876510001")                   # edit re-indexed


def test_document_upload_extract_index_delete(biz):
    body = ("Chennai Homes Realty - Cancellation policy\n\nBookings cancelled within 7 days receive a full refund of the advance.\n\n"
            "After 7 days a cancellation fee of 2 percent applies.\n\nMaintenance charges are Rs 3 per sqft per month for all apartments.").encode()
    r = upload(biz, "policies.txt", body)
    assert r.status_code == 200, r.text
    doc_id = r.json()["id"]
    doc = next(d for d in biz.get("/api/kb/documents").json()["documents"] if d["id"] == doc_id)
    assert doc["status"] == "indexed" and doc["chunk_count"] >= 1 and "raw_text" not in doc
    assert "Rs 3 per sqft" in biz.reply("What are the maintenance charges?", phone="+919876510002")
    assert biz.post(f"/api/kb/documents/{doc_id}/reindex").status_code == 200
    assert biz.delete(f"/api/kb/documents/{doc_id}").status_code == 200
    with tenant_tx(biz.tenant_id) as tx:
        assert tx.val("select count(*) from kb_chunks where document_id = %s", [doc_id]) == 0
    assert "Rs 3 per sqft" not in biz.reply("What are the maintenance charges?", phone="+919876510002")


def test_docx_upload(biz):
    from docx import Document
    d = Document()
    d.add_paragraph("Parking policy: every 2 BHK apartment includes one covered car parking slot at no extra cost.")
    buf = io.BytesIO(); d.save(buf)
    r = upload(biz, "parking.docx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    assert r.status_code == 200, r.text
    assert "covered car parking" in str(biz.post("/api/kb/search", {"query": "car parking policy"}).json())


def test_unsafe_uploads_are_rejected(biz):
    assert upload(biz, "malware.exe", b"MZ\x90\x00" * 10).status_code == 422
    assert upload(biz, "fake.pdf", b"this is not a pdf at all").status_code == 422           # extension spoofing
    assert upload(biz, "fake.docx", b"plain text pretending").status_code == 422
    assert upload(biz, "binary.txt", b"abc\x00\x00\x00def" * 10).status_code == 422
    assert upload(biz, "empty.txt", b"").status_code == 422
    assert upload(biz, "tiny.txt", b"hi").status_code == 422
    assert upload(biz, "huge.txt", b"a" * (10 * 1024 * 1024 + 5)).status_code == 422


def test_knowledge_is_isolated_per_tenant(biz, other):
    biz.post("/api/kb/faqs", {"question": "What is the secret launch offer?", "answer": "Zebra-Mango launch offer: 5 percent off this month."})
    assert "Zebra-Mango" in str(biz.post("/api/kb/search", {"query": "secret launch offer"}).json())
    assert "Zebra-Mango" not in str(other.post("/api/kb/search", {"query": "secret launch offer"}).json())
    assert "Zebra-Mango" not in other.reply("What is the secret launch offer?", phone="+919876510003")
    assert "Zebra-Mango" not in str(other.get("/api/kb/documents").json())


def test_failed_indexing_is_reported(biz, monkeypatch):
    from app.kb import indexer
    monkeypatch.setattr(indexer, "get_retriever", lambda: (_ for _ in ()).throw(RuntimeError("embedding service down")))
    r = biz.post("/api/kb/faqs", {"question": "Will this fail to index?", "answer": "It should be marked failed."})
    doc = next(d for d in biz.get("/api/kb/documents").json()["documents"] if d["id"] == r.json()["id"])
    assert doc["status"] == "failed" and "embedding service down" in doc["error"]


def test_business_profile_is_answerable(biz):
    assert biz.patch("/api/tenant", {"profile": {"address": "45 Gandhi Road, Tambaram, Chennai", "phone": "+91 44 5555 0000"}}).status_code == 200
    assert "45 Gandhi Road" in biz.reply("office address enna?", phone="+919876510004")

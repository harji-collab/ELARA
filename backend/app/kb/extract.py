"""Secure document text extraction. Files are parsed in memory and only the extracted text is stored."""
import io
import re
import zipfile

ALLOWED = {".pdf": "application/pdf", ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
           ".txt": "text/plain", ".md": "text/markdown", ".csv": "text/csv"}


class ExtractionError(ValueError):
    pass


def _validate_docx_archive(data: bytes) -> None:
    """Bound DOCX ZIP expansion before python-docx parses its XML parts."""
    max_entries = 2_000
    max_uncompressed = 50 * 1024 * 1024
    max_ratio = 100
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entries = archive.infolist()
            if len(entries) > max_entries:
                raise ExtractionError("DOCX archive contains too many files.")
            total = 0
            for entry in entries:
                name = entry.filename.replace("\\", "/")
                if name.startswith("/") or any(part == ".." for part in name.split("/")):
                    raise ExtractionError("DOCX archive contains an unsafe path.")
                if entry.flag_bits & 0x1:
                    raise ExtractionError("Encrypted DOCX archives are not supported.")
                total += entry.file_size
                if total > max_uncompressed:
                    raise ExtractionError("DOCX archive expands beyond the 50 MB processing limit.")
                if entry.file_size and (entry.compress_size == 0 or entry.file_size / entry.compress_size > max_ratio):
                    raise ExtractionError("DOCX archive compression ratio is too high.")
    except ExtractionError:
        raise
    except (zipfile.BadZipFile, OSError, ValueError) as exc:
        raise ExtractionError("This file is not a valid DOCX archive.") from exc


def validate_upload(filename: str, data: bytes, max_mb: int) -> str:
    """Returns the normalised extension or raises ExtractionError."""
    name = (filename or "").lower()
    ext = "." + name.rsplit(".", 1)[-1] if "." in name else ""
    if ext not in ALLOWED:
        raise ExtractionError("Unsupported file type. Upload PDF, DOCX, TXT, MD or CSV.")
    if not data:
        raise ExtractionError("The file is empty.")
    if len(data) > max_mb * 1024 * 1024:
        raise ExtractionError(f"File is larger than {max_mb} MB.")
    if ext == ".pdf" and not data.startswith(b"%PDF"):
        raise ExtractionError("This file is not a valid PDF.")
    if ext == ".docx" and not data.startswith(b"PK\x03\x04"):
        raise ExtractionError("This file is not a valid DOCX.")
    if ext == ".docx":
        _validate_docx_archive(data)
    if ext in (".txt", ".md", ".csv") and b"\x00" in data[:4096]:
        raise ExtractionError("This does not look like a text file.")
    return ext


def extract_text(ext: str, data: bytes) -> str:
    try:
        if ext == ".pdf":
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(data))
            if reader.is_encrypted:
                raise ExtractionError("Password-protected PDFs are not supported.")
            if len(reader.pages) > 300:
                raise ExtractionError("PDF has more than 300 pages.")
            text = "\n\n".join((p.extract_text() or "") for p in reader.pages)
        elif ext == ".docx":
            from docx import Document
            doc = Document(io.BytesIO(data))
            parts = [p.text for p in doc.paragraphs]
            for table in doc.tables:
                for row in table.rows:
                    parts.append(" | ".join(c.text.strip() for c in row.cells))
            text = "\n".join(parts)
        else:
            try:
                text = data.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = data.decode("latin-1")
    except ExtractionError:
        raise
    except Exception as e:
        raise ExtractionError(f"Could not read this file ({type(e).__name__}).") from e
    text = clean_text(text)
    if len(text) < 20:
        raise ExtractionError("No readable text found. Scanned PDFs need OCR before upload.")
    return text


def clean_text(text: str) -> str:
    text = text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t ]+", " ", text)
    text = re.sub(r"-\n(?=[a-z])", "", text)          # de-hyphenate line wraps
    text = re.sub(r"\n{3,}", "\n\n", text)
    return "\n".join(line.strip() for line in text.split("\n")).strip()


def chunk_text(text: str, size: int = 900, overlap: int = 150) -> list[str]:
    """Paragraph-aware chunking with overlap so answers that straddle a boundary stay retrievable."""
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks: list[str] = []
    cur = ""
    for p in paras:
        while len(p) > size:  # very long paragraph: split on sentence-ish boundaries
            cut = max(p.rfind(". ", 0, size), p.rfind("\n", 0, size), p.rfind(" ", 0, size))
            cut = cut + 1 if cut > size // 3 else size
            piece, p = p[:cut].strip(), p[max(cut - overlap, 1):].strip()
            if cur:
                chunks.append(cur)
                cur = ""
            chunks.append(piece)
        if len(cur) + len(p) + 2 <= size:
            cur = f"{cur}\n\n{p}" if cur else p
        else:
            chunks.append(cur)
            tail = cur[-overlap:] if overlap and len(cur) > overlap else ""
            cur = f"{tail}\n\n{p}" if tail and len(tail) + len(p) + 2 <= size else p
    if cur:
        chunks.append(cur)
    return chunks

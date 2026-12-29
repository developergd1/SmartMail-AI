"""Structure-aware text extraction and recursive character chunking for RAG knowledge sources."""

import hashlib
import io
import re
from typing import Any
from uuid import uuid4
import xml.etree.ElementTree as ET
import zipfile
import zlib

from app.core.config import get_settings
from app.schemas.rag import RagError
from app.services.spreadsheet_parser_service import SpreadsheetParserService
from app.utils.datetime import utc_now

_SUPPORTED_KNOWLEDGE_EXTENSIONS = frozenset({"txt", "md", "csv", "xlsx", "xls", "docx", "pdf"})
_MAX_XML_UNZIP_BYTES = 25 * 1024 * 1024
_PDF_STREAM_RE = re.compile(rb"stream\r?\n(.*?)\r?\nendstream", re.DOTALL)
_PDF_TEXT_TOKEN_RE = re.compile(rb"\(([^()\\]*(?:\\.[^()\\]*)*)\)")
_WS_COLLAPSE_RE = re.compile(r"[ \t]+")
_MULTI_NL_RE = re.compile(r"\n{3,}")


def _clean_text(text: str) -> str:
    normalized = text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    lines = [_WS_COLLAPSE_RE.sub(" ", line).strip() for line in normalized.split("\n")]
    return _MULTI_NL_RE.sub("\n\n", "\n".join(lines)).strip()


def _extract_docx_text(content: bytes) -> str:
    """Extract paragraph text from DOCX OOXML using Python stdlib zipfile + ElementTree."""
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as zf:
            total_size = sum(info.file_size for info in zf.infolist())
            if total_size > _MAX_XML_UNZIP_BYTES:
                raise RagError("DOCX file exceeds safe decompression limit.", status_code=413)
            if "word/document.xml" not in zf.namelist():
                raise RagError("Invalid DOCX structure: missing document.xml.", status_code=400)
            xml_bytes = zf.read("word/document.xml")
    except zipfile.BadZipFile as exc:
        raise RagError("Uploaded DOCX file is corrupted or invalid.", status_code=400) from exc

    root = ET.fromstring(xml_bytes)
    paragraphs: list[str] = []
    for elem in root.iter():
        tag = elem.tag.rsplit("}", 1)[-1]
        if tag == "p":
            texts = [
                child.text
                for child in elem.iter()
                if child.tag.rsplit("}", 1)[-1] == "t" and child.text
            ]
            line = "".join(texts).strip()
            if line:
                paragraphs.append(line)
    return "\n\n".join(paragraphs)


def _extract_pdf_text(content: bytes) -> str:
    """Extract text from PDF using pypdf when available, else stdlib stream fallback."""
    try:
        from pypdf import PdfReader  # type: ignore[import-not-found]

        reader = PdfReader(io.BytesIO(content))
        pages = [(page.extract_text() or "").strip() for page in reader.pages]
        joined = "\n\n".join(p for p in pages if p)
        if joined:
            return joined
    except Exception:
        pass

    # Pure-Python fallback for uncompressed / FlateDecode PDF text streams
    chunks: list[str] = []
    for match in _PDF_STREAM_RE.finditer(content):
        raw_stream = match.group(1)
        data = raw_stream
        try:
            data = zlib.decompress(raw_stream)
        except zlib.error:
            pass
        if b"BT" not in data and b"Tj" not in data and b"TJ" not in data:
            continue
        for tok in _PDF_TEXT_TOKEN_RE.findall(data):
            decoded = (
                tok.replace(rb"\(", b"(")
                .replace(rb"\)", b")")
                .replace(rb"\\", b"\\")
                .decode("latin-1", errors="ignore")
                .strip()
            )
            if decoded and any(ch.isalnum() for ch in decoded):
                chunks.append(decoded)
    return " ".join(chunks)


def _extract_spreadsheet_knowledge_text(filename: str, content_type: str | None, content: bytes) -> str:
    """Convert spreadsheet rows into self-contained structured text blocks without losing field pairing."""
    parser = SpreadsheetParserService()
    parsed = parser.parse_upload(filename=filename, content_type=content_type, content=content)
    rows: list[dict[str, str]] = list(parsed.get("rows") or [])
    blocks: list[str] = [
        f"Sheets: {', '.join(parsed['selected_sheets'])} (Columns: {', '.join(parsed['headers'])}; Total rows: {len(rows)})"
    ]
    for idx, row in enumerate(rows[:500], start=1):
        pairs = [f"{k}: {v}" for k, v in row.items() if str(v or "").strip()]
        if pairs:
            blocks.append(f"Row {idx} | " + " | ".join(pairs))
    return "\n".join(blocks)


def extract_document_text(
    *,
    filename: str,
    content_type: str | None,
    content: bytes,
) -> tuple[str, str]:
    """Validate and extract cleaned text from TXT, MD, CSV, XLSX, XLS, DOCX, or PDF."""
    if not filename or "." not in filename:
        raise RagError(
            "Unsupported knowledge file. Allowed types: .txt, .md, .csv, .xlsx, .xls, .docx, .pdf.",
            status_code=400,
        )
    ext = filename.rsplit(".", 1)[-1].lower().strip()
    if ext not in _SUPPORTED_KNOWLEDGE_EXTENSIONS:
        raise RagError(
            f"Unsupported knowledge file format '.{ext}'.",
            status_code=400,
        )
    if not content:
        raise RagError("Uploaded document is empty.", status_code=400)

    if ext in {"txt", "md"}:
        try:
            raw = content.decode("utf-8")
        except UnicodeDecodeError:
            raw = content.decode("latin-1", errors="ignore")
        cleaned = _clean_text(raw)
    elif ext == "docx":
        cleaned = _clean_text(_extract_docx_text(content))
    elif ext == "pdf":
        cleaned = _clean_text(_extract_pdf_text(content))
    else:
        cleaned = _clean_text(_extract_spreadsheet_knowledge_text(filename, content_type, content))

    if not cleaned:
        raise RagError(
            f"No readable text could be extracted from '{filename}'.",
            status_code=400,
            error_code="EMPTY_EXTRACTED_TEXT",
        )
    return cleaned, ext


def split_text_recursive(
    text: str,
    *,
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
) -> list[str]:
    """Structure-aware recursive character splitter preserving paragraphs and sentences."""
    settings = get_settings()
    size = max(150, chunk_size if chunk_size is not None else settings.rag_chunk_size)
    overlap = max(0, min(size // 2, chunk_overlap if chunk_overlap is not None else settings.rag_chunk_overlap))
    cleaned = _clean_text(text)
    if not cleaned:
        return []
    if len(cleaned) <= size:
        return [cleaned]

    separators = ["\n\n", "\n", ". ", "; ", " "]

    def _split(segment: str, sep_idx: int) -> list[str]:
        if len(segment) <= size or sep_idx >= len(separators):
            out: list[str] = []
            step = max(1, size - overlap)
            for start in range(0, len(segment), step):
                piece = segment[start : start + size].strip()
                if piece:
                    out.append(piece)
                if start + size >= len(segment):
                    break
            return out

        sep = separators[sep_idx]
        parts = segment.split(sep)
        if len(parts) <= 1:
            return _split(segment, sep_idx + 1)

        merged: list[str] = []
        current = ""
        for part in parts:
            piece = part.strip()
            if not piece:
                continue
            candidate = f"{current}{sep}{piece}" if current else piece
            if len(candidate) <= size:
                current = candidate
            else:
                if current:
                    merged.append(current)
                if len(piece) > size:
                    merged.extend(_split(piece, sep_idx + 1))
                    current = ""
                else:
                    current = piece
        if current:
            merged.append(current)
        return merged

    raw_chunks = _split(cleaned, 0)
    if overlap <= 0 or len(raw_chunks) <= 1:
        return raw_chunks

    with_overlap: list[str] = [raw_chunks[0]]
    for idx in range(1, len(raw_chunks)):
        prev_tail = raw_chunks[idx - 1][-overlap:].strip()
        curr = raw_chunks[idx]
        combined = f"{prev_tail} {curr}".strip() if prev_tail and not curr.startswith(prev_tail) else curr
        with_overlap.append(combined[: size + overlap])
    return with_overlap


def build_chunk_records(
    *,
    workspace_id: str,
    owner_user_id: str,
    document_id: str,
    source_filename: str,
    source_type: str,
    text: str,
    embeddings: list[list[float]],
    embedding_model: str,
    metadata: dict[str, Any] | None = None,
    chunks: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Build persisted `knowledge_chunks` documents preserving provenance and ownership."""
    chunk_texts = chunks if chunks is not None else split_text_recursive(text)
    if len(chunk_texts) != len(embeddings):
        raise RagError("Embedding count does not match chunk count.", status_code=500)
    now = utc_now()
    records: list[dict[str, Any]] = []
    for idx, (content, vec) in enumerate(zip(chunk_texts, embeddings)):
        content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
        records.append(
            {
                "_id": str(uuid4()),
                "workspace_id": workspace_id,
                "owner_user_id": owner_user_id,
                "document_id": document_id,
                "source_filename": source_filename,
                "source_type": source_type,
                "chunk_index": idx,
                "content": content,
                "content_hash": content_hash,
                "embedding": vec,
                "embedding_model": embedding_model,
                "embedding_dim": len(vec),
                "metadata": {
                    **(metadata or {}),
                    "source_filename": source_filename,
                    "chunk_index": idx,
                },
                "created_at": now,
            }
        )
    return records

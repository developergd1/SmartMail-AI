"""Strict filename sanitization, allowlist validation, and file-signature inspection."""

import io
import os
import re
import zipfile
from dataclasses import dataclass

from app.models.enums import CloudinaryResourceType

ALLOWED_EXTENSION_MIMES: dict[str, tuple[str, ...]] = {
    "pdf": ("application/pdf",),
    "doc": ("application/msword",),
    "docx": (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ),
    "txt": ("text/plain",),
    "rtf": ("application/rtf", "text/rtf"),
    "xls": ("application/vnd.ms-excel",),
    "xlsx": (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ),
    "csv": ("text/csv", "application/csv", "application/vnd.ms-excel", "text/plain"),
    "ppt": ("application/vnd.ms-powerpoint",),
    "pptx": (
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ),
    "jpg": ("image/jpeg",),
    "jpeg": ("image/jpeg",),
    "png": ("image/png",),
    "webp": ("image/webp",),
}

CANONICAL_MIME_BY_EXTENSION: dict[str, str] = {
    ext: mimes[0] for ext, mimes in ALLOWED_EXTENSION_MIMES.items()
}

IMAGE_EXTENSIONS = frozenset({"jpg", "jpeg", "png", "webp"})
RAW_DOCUMENT_EXTENSIONS = frozenset(
    {"doc", "docx", "txt", "rtf", "xls", "xlsx", "csv", "ppt", "pptx"}
)

# Browser uploaders occasionally send generic fallback MIME types; explicit web/exec types are rejected.
DANGEROUS_MIME_PREFIXES = (
    "application/x-msdownload",
    "application/x-dosexec",
    "application/x-executable",
    "application/x-sh",
    "application/javascript",
    "text/javascript",
    "text/html",
    "application/xhtml+xml",
    "image/svg+xml",
)

DANGEROUS_TEXT_MARKERS = (
    b"<!doctype html",
    b"<html",
    b"<script",
    b"<svg",
    b"<?php",
)

EXECUTABLE_MAGIC_PREFIXES = (
    b"MZ",
    b"\x7fELF",
    b"\xfe\xed\xfa\xce",
    b"\xfe\xed\xfa\xcf",
    b"\xce\xfa\xed\xfe",
    b"\xcf\xfa\xed\xfe",
    b"\xca\xfe\xba\xbe",
    b"#!",
)

OLE2_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
ZIP_MAGIC = b"PK\x03\x04"

_OOXML_REQUIRED_DIR = {
    "docx": "word/",
    "xlsx": "xl/",
    "pptx": "ppt/",
}

_FILENAME_CLEAN_RE = re.compile(r"[^\w.\- ()\[\]]+")


class FileValidationError(ValueError):
    """Structured file validation failure safe to show to clients."""

    def __init__(self, message: str, *, error_code: str = "invalid_file") -> None:
        super().__init__(message)
        self.error_code = error_code


@dataclass(frozen=True)
class ValidatedFileDescriptor:
    """Normalized, safe descriptor produced by backend file validation."""

    original_filename: str
    file_extension: str
    canonical_mime_type: str
    resource_type: CloudinaryResourceType


def sanitize_filename(raw_filename: str) -> str:
    """Validate and sanitize a user-provided filename against traversal and header injection."""
    if not raw_filename or not isinstance(raw_filename, str):
        raise FileValidationError("Filename is required.", error_code="invalid_filename")

    if any(ch in raw_filename for ch in ("\x00", "\r", "\n")):
        raise FileValidationError(
            "Filename contains forbidden control characters.",
            error_code="dangerous_filename",
        )

    if "/" in raw_filename or "\\" in raw_filename or ".." in raw_filename:
        raise FileValidationError(
            "Filename cannot contain path traversal or directory separators.",
            error_code="path_traversal_rejected",
        )

    base = os.path.basename(raw_filename).strip().lstrip(".")
    cleaned = _FILENAME_CLEAN_RE.sub("_", base).strip()
    if not cleaned or len(cleaned) > 180 or "." not in cleaned:
        raise FileValidationError(
            "Filename is invalid or missing a supported extension.",
            error_code="invalid_filename",
        )
    return cleaned


def extract_extension(filename: str) -> str:
    """Return lowercased file extension without leading dot."""
    if "." not in filename:
        raise FileValidationError("File extension is required.", error_code="missing_extension")
    ext = filename.rsplit(".", 1)[1].lower().strip()
    if ext not in ALLOWED_EXTENSION_MIMES:
        raise FileValidationError(
            f"Unsupported file format '.{ext}'.",
            error_code="unsupported_file_type",
        )
    return ext


def validate_declared_mime(extension: str, declared_mime: str | None) -> str:
    """Check browser MIME hint against dangerous types and return canonical MIME type."""
    normalized = (declared_mime or "").split(";", 1)[0].strip().lower()
    canonical = CANONICAL_MIME_BY_EXTENSION[extension]

    if not normalized or normalized == "application/octet-stream":
        return canonical

    if any(normalized.startswith(bad) for bad in DANGEROUS_MIME_PREFIXES):
        raise FileValidationError(
            f"Blocked MIME type '{normalized}'.",
            error_code="blocked_mime_type",
        )

    allowed = ALLOWED_EXTENSION_MIMES[extension]
    if normalized not in allowed:
        raise FileValidationError(
            f"Declared MIME type '{normalized}' does not match '.{extension}'.",
            error_code="mime_mismatch",
        )
    return canonical


def inspect_file_signature(
    *,
    extension: str,
    header_bytes: bytes,
    full_bytes: bytes | None = None,
) -> CloudinaryResourceType:
    """Verify actual binary/text signature matches the declared extension and pick resource type."""
    sample = full_bytes if full_bytes is not None else header_bytes
    if not sample:
        raise FileValidationError("File cannot be empty.", error_code="empty_file")

    for magic in EXECUTABLE_MAGIC_PREFIXES:
        if sample.startswith(magic):
            raise FileValidationError(
                "Executable or script files are not allowed.",
                error_code="executable_rejected",
            )

    lowered_prefix = sample[:2048].lstrip().lower()
    if any(marker in lowered_prefix for marker in DANGEROUS_TEXT_MARKERS):
        raise FileValidationError(
            "HTML, SVG, or script content cannot be uploaded as a document.",
            error_code="script_content_rejected",
        )

    if extension in {"jpg", "jpeg"}:
        if not sample.startswith(b"\xff\xd8\xff"):
            raise FileValidationError(
                "File content does not match a valid JPEG image.",
                error_code="content_mismatch",
            )
        return CloudinaryResourceType.IMAGE

    if extension == "png":
        if not sample.startswith(b"\x89PNG\r\n\x1a\n"):
            raise FileValidationError(
                "File content does not match a valid PNG image.",
                error_code="content_mismatch",
            )
        return CloudinaryResourceType.IMAGE

    if extension == "webp":
        if len(sample) < 12 or sample[:4] != b"RIFF" or sample[8:12] != b"WEBP":
            raise FileValidationError(
                "File content does not match a valid WEBP image.",
                error_code="content_mismatch",
            )
        return CloudinaryResourceType.IMAGE

    if extension == "pdf":
        if not sample.lstrip().startswith(b"%PDF-"):
            raise FileValidationError(
                "File content does not match a valid PDF document.",
                error_code="content_mismatch",
            )
        if full_bytes is not None and len(full_bytes) < 16:
            raise FileValidationError(
                "PDF file appears corrupted or truncated.",
                error_code="corrupted_file",
            )
        # Password-protected/encrypted PDFs must use Cloudinary raw delivery rather than image PDF pipeline.
        if b"/Encrypt" in sample:
            return CloudinaryResourceType.RAW
        return CloudinaryResourceType.IMAGE

    if extension in {"doc", "xls", "ppt"}:
        if not sample.startswith(OLE2_MAGIC):
            raise FileValidationError(
                f"File content does not match a valid .{extension} document.",
                error_code="content_mismatch",
            )
        return CloudinaryResourceType.RAW

    if extension in {"docx", "xlsx", "pptx"}:
        if not sample.startswith(ZIP_MAGIC):
            raise FileValidationError(
                f"File content does not match a valid .{extension} archive.",
                error_code="content_mismatch",
            )
        if full_bytes is not None:
            required_prefix = _OOXML_REQUIRED_DIR[extension]
            try:
                with zipfile.ZipFile(io.BytesIO(full_bytes)) as zf:
                    names = zf.namelist()
                    if not any(name.startswith(required_prefix) for name in names):
                        raise FileValidationError(
                            f"Archive does not contain valid .{extension} structure.",
                            error_code="content_mismatch",
                        )
            except zipfile.BadZipFile as exc:
                raise FileValidationError(
                    f"The .{extension} file is corrupted or unreadable.",
                    error_code="corrupted_file",
                ) from exc
        return CloudinaryResourceType.RAW

    if extension == "rtf":
        if not sample.lstrip().startswith(b"{\\rtf"):
            raise FileValidationError(
                "File content does not match a valid RTF document.",
                error_code="content_mismatch",
            )
        return CloudinaryResourceType.RAW

    if extension in {"txt", "csv"}:
        if b"\x00" in sample:
            raise FileValidationError(
                f"Binary content is not allowed inside .{extension} files.",
                error_code="content_mismatch",
            )
        try:
            sample.decode("utf-8")
        except UnicodeDecodeError:
            try:
                sample.decode("latin-1")
            except UnicodeDecodeError as exc:
                raise FileValidationError(
                    f"Text encoding inside .{extension} file is invalid.",
                    error_code="corrupted_file",
                ) from exc
        return CloudinaryResourceType.RAW

    raise FileValidationError(
        f"Unsupported extension '.{extension}'.",
        error_code="unsupported_file_type",
    )

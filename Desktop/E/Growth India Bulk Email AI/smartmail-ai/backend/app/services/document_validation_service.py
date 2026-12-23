"""Backend validation service for document metadata, size limits, and signatures."""

import base64
import binascii

from fastapi import HTTPException, status

from app.core.config import get_settings
from app.models.enums import CloudinaryResourceType
from app.utils.file_validation import (
    RAW_DOCUMENT_EXTENSIONS,
    FileValidationError,
    ValidatedFileDescriptor,
    extract_extension,
    inspect_file_signature,
    sanitize_filename,
    validate_declared_mime,
)


class DocumentValidationService:
    """Enforces strict backend limits, filename safety, MIME checks, and file signatures."""

    def validate_size(self, file_size: int) -> None:
        settings = get_settings()
        if file_size <= 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded file cannot be empty.",
            )
        if file_size > settings.max_file_size_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"File exceeds the maximum allowed size of {settings.max_file_size_mb} MB.",
            )

    def decode_optional_header(self, header_base64: str | None) -> bytes | None:
        if header_base64 is None:
            return None
        cleaned = header_base64.strip()
        if not cleaned:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File header sample cannot be empty.",
            )
        try:
            decoded = base64.b64decode(cleaned.encode("ascii"), validate=True)
        except (ValueError, binascii.Error) as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid base64 file header sample.",
            ) from exc
        if len(decoded) > 32768:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Header preview sample exceeds allowed size.",
            )
        return decoded

    def validate_initiation(
        self,
        *,
        raw_filename: str,
        file_size: int,
        declared_mime: str | None,
        header_bytes: bytes | None = None,
    ) -> ValidatedFileDescriptor:
        self.validate_size(file_size)

        try:
            original_filename = sanitize_filename(raw_filename)
            ext = extract_extension(original_filename)
            canonical_mime = validate_declared_mime(ext, declared_mime)
            if header_bytes is not None:
                resource_type = inspect_file_signature(
                    extension=ext,
                    header_bytes=header_bytes,
                )
            else:
                resource_type = (
                    CloudinaryResourceType.RAW
                    if ext in RAW_DOCUMENT_EXTENSIONS
                    else CloudinaryResourceType.IMAGE
                )
        except FileValidationError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc

        return ValidatedFileDescriptor(
            original_filename=original_filename,
            file_extension=ext,
            canonical_mime_type=canonical_mime,
            resource_type=resource_type,
        )

    def validate_full_file(
        self,
        *,
        raw_filename: str,
        declared_mime: str | None,
        content: bytes,
    ) -> ValidatedFileDescriptor:
        self.validate_size(len(content))

        try:
            original_filename = sanitize_filename(raw_filename)
            ext = extract_extension(original_filename)
            canonical_mime = validate_declared_mime(ext, declared_mime)
            resource_type = inspect_file_signature(
                extension=ext,
                header_bytes=content[:8192],
                full_bytes=content,
            )
        except FileValidationError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc

        return ValidatedFileDescriptor(
            original_filename=original_filename,
            file_extension=ext,
            canonical_mime_type=canonical_mime,
            resource_type=resource_type,
        )

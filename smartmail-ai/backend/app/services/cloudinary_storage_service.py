"""Cloudinary SDK wrapper for authenticated uploads, verification, signed URLs, and deletion."""

from dataclasses import dataclass
import time
from typing import Any, BinaryIO

import cloudinary
import cloudinary.api
import cloudinary.exceptions
import cloudinary.uploader
import cloudinary.utils
from fastapi import HTTPException, status
import httpx

from app.core.config import get_settings
from app.core.logging import logger
from app.models.enums import CloudinaryDeliveryType, CloudinaryResourceType


class CloudinaryStorageError(Exception):
    """Structured non-sensitive Cloudinary integration failure."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int = status.HTTP_502_BAD_GATEWAY,
        error_code: str = "cloudinary_error",
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code


@dataclass
class UploadedAssetMetadata:
    """Authoritative asset attributes returned by Cloudinary after upload or verification."""

    asset_id: str
    public_id: str
    resource_type: CloudinaryResourceType
    delivery_type: CloudinaryDeliveryType
    bytes: int
    version: int | None = None


def configure_cloudinary() -> tuple[str, str, str]:
    """Verify required Cloudinary credentials exist and configure the global SDK safely."""
    settings = get_settings()
    if not settings.is_cloudinary_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Cloudinary storage is not configured. Set CLOUDINARY_CLOUD_NAME, "
                "CLOUDINARY_API_KEY, and CLOUDINARY_API_SECRET."
            ),
        )

    cloudinary.config(
        cloud_name=settings.cloudinary_cloud_name,
        api_key=settings.cloudinary_api_key,
        api_secret=settings.cloudinary_api_secret,
        secure=True,
    )
    return (
        settings.cloudinary_cloud_name,
        settings.cloudinary_api_key,
        settings.cloudinary_api_secret,
    )


def build_public_id(
    *,
    workspace_id: str,
    document_id: str,
    file_extension: str,
    resource_type: CloudinaryResourceType,
) -> str:
    """Generate a backend-controlled, unpredictable Cloudinary public_id scoped to workspace."""
    base = f"smartmail-documents/workspace_{workspace_id}/{document_id}"
    if resource_type == CloudinaryResourceType.RAW:
        return f"{base}.{file_extension}"
    return base


class CloudinaryStorageService:
    """Handles authenticated Cloudinary storage operations without exposing secrets."""

    def create_signed_upload_params(
        self,
        *,
        public_id: str,
        resource_type: CloudinaryResourceType,
    ) -> dict[str, Any]:
        cloud_name, api_key, api_secret = configure_cloudinary()
        timestamp = int(time.time())
        params_to_sign = {
            "overwrite": "false",
            "public_id": public_id,
            "timestamp": timestamp,
            "type": str(CloudinaryDeliveryType.AUTHENTICATED),
            "unique_filename": "false",
        }
        signature = cloudinary.utils.api_sign_request(params_to_sign, api_secret)

        return {
            "upload_url": f"https://api.cloudinary.com/v1_1/{cloud_name}/{resource_type}/upload",
            "cloud_name": cloud_name,
            "api_key": api_key,
            "timestamp": timestamp,
            "signature": signature,
            "public_id": public_id,
            "resource_type": str(resource_type),
            "delivery_type": str(CloudinaryDeliveryType.AUTHENTICATED),
            "overwrite": False,
            "unique_filename": False,
        }

    def upload_file(
        self,
        file_obj: BinaryIO,
        *,
        public_id: str,
        resource_type: CloudinaryResourceType,
    ) -> UploadedAssetMetadata:
        configure_cloudinary()
        try:
            result = cloudinary.uploader.upload(
                file_obj,
                public_id=public_id,
                resource_type=str(resource_type),
                type=str(CloudinaryDeliveryType.AUTHENTICATED),
                overwrite=False,
                unique_filename=False,
                use_filename=False,
                timeout=30,
            )
        except cloudinary.exceptions.AuthorizationRequired as exc:
            logger.error("Cloudinary authorization failed during upload.")
            raise CloudinaryStorageError(
                "Cloudinary credentials were rejected by the storage provider.",
                status_code=status.HTTP_502_BAD_GATEWAY,
                error_code="cloudinary_auth_failed",
            ) from exc
        except cloudinary.exceptions.Error as exc:
            logger.warning("Cloudinary upload failed (%s).", type(exc).__name__)
            raise CloudinaryStorageError(
                "Cloudinary upload failed. Please retry.",
                status_code=status.HTTP_502_BAD_GATEWAY,
                error_code="cloudinary_upload_failed",
            ) from exc
        except Exception as exc:
            logger.warning("Unexpected upload transport error (%s).", type(exc).__name__)
            raise CloudinaryStorageError(
                "Document upload to storage timed out or failed.",
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                error_code="cloudinary_timeout",
            ) from exc

        actual_type = str(result.get("type") or "")
        actual_resource_type = str(result.get("resource_type") or "")
        actual_public_id = str(result.get("public_id") or "")
        actual_asset_id = str(result.get("asset_id") or "")
        actual_bytes = int(result.get("bytes") or 0)

        if (
            actual_type != str(CloudinaryDeliveryType.AUTHENTICATED)
            or actual_public_id != public_id
            or not actual_asset_id
        ):
            raise CloudinaryStorageError(
                "Uploaded asset did not satisfy authenticated storage policy.",
                status_code=status.HTTP_502_BAD_GATEWAY,
                error_code="delivery_policy_violation",
            )

        return UploadedAssetMetadata(
            asset_id=actual_asset_id,
            public_id=actual_public_id,
            resource_type=CloudinaryResourceType(actual_resource_type or str(resource_type)),
            delivery_type=CloudinaryDeliveryType.AUTHENTICATED,
            bytes=actual_bytes,
            version=int(result["version"]) if result.get("version") is not None else None,
        )

    def verify_uploaded_asset(
        self,
        *,
        expected_public_id: str,
        expected_resource_type: CloudinaryResourceType,
        version: int,
        signature: str,
    ) -> UploadedAssetMetadata:
        configure_cloudinary()
        try:
            valid_sig = cloudinary.utils.verify_api_response_signature(
                expected_public_id,
                version,
                signature,
            )
        except Exception as exc:
            raise CloudinaryStorageError(
                "Unable to verify Cloudinary upload signature.",
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="invalid_upload_signature",
            ) from exc

        if not valid_sig:
            raise CloudinaryStorageError(
                "Cloudinary upload response signature is invalid.",
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="invalid_upload_signature",
            )

        try:
            resource = cloudinary.api.resource(
                expected_public_id,
                resource_type=str(expected_resource_type),
                type=str(CloudinaryDeliveryType.AUTHENTICATED),
            )
        except cloudinary.exceptions.NotFound as exc:
            raise CloudinaryStorageError(
                "Uploaded asset was not found in authenticated Cloudinary storage.",
                status_code=status.HTTP_404_NOT_FOUND,
                error_code="cloudinary_asset_not_found",
            ) from exc
        except cloudinary.exceptions.Error as exc:
            logger.warning("Cloudinary resource verification failed (%s).", type(exc).__name__)
            raise CloudinaryStorageError(
                "Unable to verify uploaded asset with Cloudinary.",
                status_code=status.HTTP_502_BAD_GATEWAY,
                error_code="cloudinary_verify_failed",
            ) from exc

        actual_type = str(resource.get("type") or "")
        actual_public_id = str(resource.get("public_id") or "")
        actual_asset_id = str(resource.get("asset_id") or "")
        actual_resource_type = str(resource.get("resource_type") or expected_resource_type)
        actual_bytes = int(resource.get("bytes") or 0)

        if (
            actual_type != str(CloudinaryDeliveryType.AUTHENTICATED)
            or actual_public_id != expected_public_id
            or not actual_asset_id
        ):
            raise CloudinaryStorageError(
                "Uploaded asset access control mismatch.",
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="delivery_policy_violation",
            )

        return UploadedAssetMetadata(
            asset_id=actual_asset_id,
            public_id=actual_public_id,
            resource_type=CloudinaryResourceType(actual_resource_type),
            delivery_type=CloudinaryDeliveryType.AUTHENTICATED,
            bytes=actual_bytes,
            version=version,
        )

    def fetch_asset_header(
        self,
        *,
        public_id: str,
        file_extension: str,
        resource_type: CloudinaryResourceType,
        max_bytes: int = 8192,
    ) -> bytes:
        """Fetch only the initial bytes of an uploaded asset for post-direct-upload signature check."""
        signed_url, _ = self.generate_signed_delivery_url(
            public_id=public_id,
            file_extension=file_extension,
            resource_type=resource_type,
            delivery_type=CloudinaryDeliveryType.AUTHENTICATED,
            attachment=False,
        )
        try:
            with httpx.Client(timeout=10.0) as client:
                with client.stream(
                    "GET",
                    signed_url,
                    headers={"Range": f"bytes=0-{max_bytes - 1}"},
                ) as response:
                    if response.status_code not in (200, 206):
                        raise CloudinaryStorageError(
                            "Unable to read uploaded asset for validation.",
                            status_code=status.HTTP_502_BAD_GATEWAY,
                            error_code="cloudinary_read_failed",
                        )
                    collected = bytearray()
                    for chunk in response.iter_bytes(4096):
                        collected.extend(chunk)
                        if len(collected) >= max_bytes:
                            break
                    return bytes(collected[:max_bytes])
        except CloudinaryStorageError:
            raise
        except Exception as exc:
            raise CloudinaryStorageError(
                "Failed to inspect uploaded asset content.",
                status_code=status.HTTP_502_BAD_GATEWAY,
                error_code="cloudinary_read_failed",
            ) from exc

    def generate_signed_delivery_url(
        self,
        *,
        public_id: str,
        file_extension: str,
        resource_type: CloudinaryResourceType,
        delivery_type: CloudinaryDeliveryType,
        attachment: bool,
    ) -> tuple[str, int]:
        """Generate a short-lived signed Cloudinary download/preview URL (expires_at enforced)."""
        configure_cloudinary()
        if delivery_type != CloudinaryDeliveryType.AUTHENTICATED:
            raise CloudinaryStorageError(
                "Refusing to generate delivery URL for non-authenticated asset.",
                status_code=status.HTTP_403_FORBIDDEN,
                error_code="insecure_delivery_blocked",
            )

        settings = get_settings()
        expires_at = int(time.time()) + settings.document_url_expiry_seconds
        fmt = "" if resource_type == CloudinaryResourceType.RAW else file_extension

        try:
            url = cloudinary.utils.private_download_url(
                public_id,
                fmt,
                resource_type=str(resource_type),
                type=str(delivery_type),
                attachment=attachment,
                expires_at=expires_at,
                secure=True,
            )
        except Exception as exc:
            logger.warning("Signed Cloudinary URL generation failed (%s).", type(exc).__name__)
            raise CloudinaryStorageError(
                "Could not generate secure document access URL.",
                status_code=status.HTTP_502_BAD_GATEWAY,
                error_code="signed_url_failed",
            ) from exc

        return url, expires_at

    def delete_asset(
        self,
        *,
        public_id: str,
        resource_type: CloudinaryResourceType,
        delivery_type: CloudinaryDeliveryType = CloudinaryDeliveryType.AUTHENTICATED,
    ) -> None:
        """Delete a Cloudinary asset using its stored public_id, resource_type, and delivery_type."""
        configure_cloudinary()
        try:
            result = cloudinary.uploader.destroy(
                public_id,
                resource_type=str(resource_type),
                type=str(delivery_type),
                invalidate=True,
                timeout=15,
            )
        except cloudinary.exceptions.Error as exc:
            logger.warning("Cloudinary asset deletion failed (%s).", type(exc).__name__)
            raise CloudinaryStorageError(
                "Failed to delete file from Cloudinary storage. Retry deletion.",
                status_code=status.HTTP_502_BAD_GATEWAY,
                error_code="cloudinary_delete_failed",
            ) from exc
        except Exception as exc:
            logger.warning("Unexpected Cloudinary delete error (%s).", type(exc).__name__)
            raise CloudinaryStorageError(
                "Cloudinary deletion request failed.",
                status_code=status.HTTP_502_BAD_GATEWAY,
                error_code="cloudinary_delete_failed",
            ) from exc

        outcome = str(result.get("result") or "")
        if outcome not in {"ok", "not found"}:
            raise CloudinaryStorageError(
                "Cloudinary did not confirm asset deletion.",
                status_code=status.HTTP_502_BAD_GATEWAY,
                error_code="cloudinary_delete_unconfirmed",
            )

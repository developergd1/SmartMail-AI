"""Workspace-isolated Document Management API routes (Cloudinary + MongoDB)."""

from typing import Literal

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile, status

from app.api.dependencies.auth import AuthContext, get_current_auth_context
from app.middleware.rate_limiter import enforce_rate_limit, get_client_ip
from app.schemas.documents import (
    AttachmentValidationRequest,
    AttachmentValidationResponse,
    DocumentActionResponse,
    DocumentBatchUploadResponse,
    DocumentConfigResponse,
    DocumentDownloadResponse,
    DocumentListResponse,
    DocumentPreviewResponse,
    DocumentUploadCompleteRequest,
    DocumentUploadInitiateRequest,
    DocumentUploadInitiateResponse,
)
from app.services.document_service import DocumentService

router = APIRouter(prefix="/documents", tags=["Documents"])


@router.get(
    "/config",
    response_model=DocumentConfigResponse,
    summary="Get non-secret upload configuration and Cloudinary readiness",
)
def get_document_config(
    _: AuthContext = Depends(get_current_auth_context),
) -> DocumentConfigResponse:
    return DocumentService().get_config()


@router.post(
    "/upload/initiate",
    response_model=DocumentUploadInitiateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Validate file metadata and issue short-lived signed Cloudinary upload parameters",
)
def initiate_document_upload(
    payload: DocumentUploadInitiateRequest,
    request: Request,
    auth: AuthContext = Depends(get_current_auth_context),
) -> DocumentUploadInitiateResponse:
    enforce_rate_limit(request, scope="doc_upload_init", max_attempts=60)
    return DocumentService().initiate_upload(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        payload=payload,
        client_ip=get_client_ip(request),
    )


@router.post(
    "/upload/complete",
    response_model=DocumentActionResponse,
    summary="Verify Cloudinary direct upload signature, asset policy, and promote document to available",
)
def complete_document_upload(
    payload: DocumentUploadCompleteRequest,
    request: Request,
    auth: AuthContext = Depends(get_current_auth_context),
) -> DocumentActionResponse:
    document = DocumentService().complete_upload(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        payload=payload,
        client_ip=get_client_ip(request),
    )
    return DocumentActionResponse(
        success=True,
        message="Document uploaded and verified successfully.",
        data=document,
    )


@router.post(
    "/upload",
    response_model=DocumentActionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload and validate a single document via FastAPI streaming into Cloudinary",
)
def upload_single_document(
    request: Request,
    file: UploadFile = File(...),
    auth: AuthContext = Depends(get_current_auth_context),
) -> DocumentActionResponse:
    enforce_rate_limit(request, scope="doc_upload", max_attempts=40)
    document = DocumentService().upload_single_file(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        upload_file=file,
        client_ip=get_client_ip(request),
    )
    return DocumentActionResponse(
        success=True,
        message="Document uploaded successfully.",
        data=document,
    )


@router.post(
    "/upload/multiple",
    response_model=DocumentBatchUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload multiple documents independently with per-file success/failure status",
)
def upload_multiple_documents(
    request: Request,
    files: list[UploadFile] = File(...),
    auth: AuthContext = Depends(get_current_auth_context),
) -> DocumentBatchUploadResponse:
    enforce_rate_limit(request, scope="doc_upload_batch", max_attempts=20)
    return DocumentService().upload_multiple_files(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        files=files,
        client_ip=get_client_ip(request),
    )


@router.get(
    "",
    response_model=DocumentListResponse,
    summary="List paginated workspace documents with search, filter, and sort controls",
)
def list_documents(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=10, ge=1, le=50),
    search: str | None = Query(default=None, max_length=120),
    file_type: str | None = Query(default=None, max_length=32),
    status_filter: str | None = Query(default=None, alias="status", max_length=32),
    sort_by: Literal["created_at", "filename", "original_filename", "file_size"] = Query(
        default="created_at"
    ),
    sort_order: Literal["asc", "desc"] = Query(default="desc"),
    auth: AuthContext = Depends(get_current_auth_context),
) -> DocumentListResponse:
    pagination = DocumentService().list_documents(
        workspace_id=auth.workspace_id,
        page=page,
        limit=limit,
        search=search,
        file_type=file_type,
        status_filter=status_filter,
        sort_by=sort_by,
        sort_order=sort_order,
    )
    return DocumentListResponse(success=True, data=pagination)


@router.get(
    "/{document_id}",
    response_model=DocumentActionResponse,
    summary="Retrieve single workspace document metadata",
)
def get_document(
    document_id: str,
    auth: AuthContext = Depends(get_current_auth_context),
) -> DocumentActionResponse:
    doc = DocumentService().get_document(
        workspace_id=auth.workspace_id,
        document_id=document_id,
    )
    return DocumentActionResponse(
        success=True,
        message="Document retrieved.",
        data=doc,
    )


@router.get(
    "/{document_id}/preview",
    response_model=DocumentPreviewResponse,
    summary="Generate short-lived signed preview access or text content for supported formats",
)
def preview_document(
    document_id: str,
    auth: AuthContext = Depends(get_current_auth_context),
) -> DocumentPreviewResponse:
    preview = DocumentService().get_preview(
        workspace_id=auth.workspace_id,
        document_id=document_id,
    )
    return DocumentPreviewResponse(success=True, data=preview)


@router.get(
    "/{document_id}/download",
    response_model=DocumentDownloadResponse,
    summary="Generate signed download access or stream file bytes with sanitized filename",
)
def download_document(
    document_id: str,
    stream: bool = Query(default=False),
    inline: bool = Query(default=False),
    auth: AuthContext = Depends(get_current_auth_context),
):
    service = DocumentService()
    if stream:
        return service.stream_download(
            workspace_id=auth.workspace_id,
            document_id=document_id,
            inline=inline,
        )
    data = service.get_download(
        workspace_id=auth.workspace_id,
        document_id=document_id,
    )
    return DocumentDownloadResponse(success=True, data=data)


@router.delete(
    "/{document_id}",
    response_model=DocumentActionResponse,
    summary="Delete document from Cloudinary storage and soft-delete MongoDB metadata",
)
def delete_document(
    document_id: str,
    request: Request,
    auth: AuthContext = Depends(get_current_auth_context),
) -> DocumentActionResponse:
    deleted = DocumentService().delete_document(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        document_id=document_id,
        client_ip=get_client_ip(request),
    )
    return DocumentActionResponse(
        success=True,
        message="Document deleted successfully.",
        data=deleted,
    )


@router.post(
    "/attachments/validate",
    response_model=AttachmentValidationResponse,
    summary="Validate selected document IDs for workspace ownership and attachment availability",
)
def validate_attachments(
    payload: AttachmentValidationRequest,
    auth: AuthContext = Depends(get_current_auth_context),
) -> AttachmentValidationResponse:
    return DocumentService().validate_attachments(
        workspace_id=auth.workspace_id,
        document_ids=payload.document_ids,
    )

import {
  API_BASE_URL,
  ApiError,
  apiRequest,
  getActiveAccessToken,
} from "@/services/api";
import type {
  AttachmentValidationResponse,
  CloudinaryDirectUploadResult,
  DocumentActionResponse,
  DocumentConfig,
  DocumentDownloadResponse,
  DocumentListResponse,
  DocumentPreviewResponse,
  DocumentUploadInitiateResponse,
  SignedUploadParameters,
} from "@/types/document";
import { readFileHeaderBase64 } from "@/utils/file";

export interface ListDocumentsQuery {
  page?: number;
  limit?: number;
  search?: string;
  fileType?: string;
  status?: string;
  sortBy?: "created_at" | "filename" | "file_size";
  sortOrder?: "asc" | "desc";
}

export function getDocumentConfig(): Promise<DocumentConfig> {
  return apiRequest<DocumentConfig>("/documents/config");
}

export async function initiateDocumentUpload(
  file: File
): Promise<DocumentUploadInitiateResponse> {
  const fileHeaderBase64 = await readFileHeaderBase64(file);
  return apiRequest<DocumentUploadInitiateResponse>("/documents/upload/initiate", {
    method: "POST",
    body: JSON.stringify({
      original_filename: file.name,
      file_size: file.size,
      mime_type: file.type || null,
      file_header_base64: fileHeaderBase64 ?? null,
    }),
  });
}

export function uploadToCloudinaryDirect(
  file: File,
  uploadParams: SignedUploadParameters,
  onProgress: (percent: number) => void
): Promise<CloudinaryDirectUploadResult> {
  return new Promise((resolve, reject) => {
    const formData = new FormData();
    formData.append("file", file);
    formData.append("api_key", uploadParams.api_key);
    formData.append("timestamp", String(uploadParams.timestamp));
    formData.append("signature", uploadParams.signature);
    formData.append("public_id", uploadParams.public_id);
    formData.append("type", uploadParams.delivery_type);
    formData.append("overwrite", String(uploadParams.overwrite));
    formData.append("unique_filename", String(uploadParams.unique_filename));

    const xhr = new XMLHttpRequest();
    xhr.open("POST", uploadParams.upload_url, true);
    xhr.timeout = 120000;

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && event.total > 0) {
        onProgress(Math.min(99, Math.round((event.loaded / event.total) * 100)));
      }
    };

    xhr.onload = () => {
      try {
        const parsed = JSON.parse(xhr.responseText || "{}");
        if (xhr.status >= 200 && xhr.status < 300) {
          onProgress(100);
          resolve({
            asset_id: parsed.asset_id,
            public_id: parsed.public_id,
            version: Number(parsed.version),
            signature: String(parsed.signature),
            resource_type: parsed.resource_type,
          });
        } else {
          const message =
            parsed?.error?.message ||
            `Cloudinary rejected upload (status ${xhr.status}).`;
          reject(new Error(message));
        }
      } catch {
        reject(new Error(`Cloudinary upload failed with status ${xhr.status}.`));
      }
    };

    xhr.onerror = () => {
      reject(new Error("Network error while uploading directly to Cloudinary."));
    };

    xhr.ontimeout = () => {
      reject(new Error("Document upload timed out."));
    };

    xhr.send(formData);
  });
}

export function completeDocumentUpload(payload: {
  document_id: string;
  cloudinary_public_id: string;
  cloudinary_asset_id?: string;
  version: number;
  signature: string;
  resource_type?: "image" | "raw";
}): Promise<DocumentActionResponse> {
  return apiRequest<DocumentActionResponse>("/documents/upload/complete", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function uploadSingleFileSignedFlow(
  file: File,
  onProgress: (percent: number) => void
): Promise<DocumentActionResponse> {
  onProgress(5);
  const initRes = await initiateDocumentUpload(file);
  const cloudinaryRes = await uploadToCloudinaryDirect(
    file,
    initRes.upload_params,
    (pct) => onProgress(Math.max(10, Math.round(pct * 0.9)))
  );
  const completed = await completeDocumentUpload({
    document_id: initRes.document_id,
    cloudinary_public_id: cloudinaryRes.public_id,
    cloudinary_asset_id: cloudinaryRes.asset_id,
    version: cloudinaryRes.version,
    signature: cloudinaryRes.signature,
    resource_type: cloudinaryRes.resource_type ?? initRes.upload_params.resource_type,
  });
  onProgress(100);
  return completed;
}

export function listDocuments(
  query: ListDocumentsQuery = {}
): Promise<DocumentListResponse> {
  const params = new URLSearchParams();
  params.set("page", String(query.page ?? 1));
  params.set("limit", String(query.limit ?? 10));
  if (query.search?.trim()) params.set("search", query.search.trim());
  if (query.fileType && query.fileType !== "all") {
    params.set("file_type", query.fileType);
  }
  if (query.status && query.status !== "all") {
    params.set("status", query.status);
  }
  if (query.sortBy) params.set("sort_by", query.sortBy);
  if (query.sortOrder) params.set("sort_order", query.sortOrder);

  return apiRequest<DocumentListResponse>(`/documents?${params.toString()}`);
}

export function getDocumentPreview(
  documentId: string
): Promise<DocumentPreviewResponse> {
  return apiRequest<DocumentPreviewResponse>(
    `/documents/${encodeURIComponent(documentId)}/preview`
  );
}

export function getDocumentDownload(
  documentId: string
): Promise<DocumentDownloadResponse> {
  return apiRequest<DocumentDownloadResponse>(
    `/documents/${encodeURIComponent(documentId)}/download`
  );
}

export async function downloadDocumentWithFilename(
  documentId: string
): Promise<void> {
  const info = await getDocumentDownload(documentId);
  const accessToken = getActiveAccessToken();
  const streamUrl = `${API_BASE_URL}/documents/${encodeURIComponent(
    documentId
  )}/download?stream=true`;

  const response = await fetch(streamUrl, {
    credentials: "include",
    headers: accessToken ? { Authorization: `Bearer ${accessToken}` } : undefined,
  });

  if (!response.ok) {
    let message = `Unable to download '${info.data.original_filename}'.`;
    try {
      const payload = (await response.json()) as { detail?: string };
      if (payload?.detail) message = payload.detail;
    } catch {
      // Keep default error message when non-JSON stream fails.
    }
    throw new ApiError(message, response.status);
  }

  const blob = await response.blob();
  const objectUrl = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = objectUrl;
  link.download = info.data.original_filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
}

export function deleteDocument(
  documentId: string
): Promise<DocumentActionResponse> {
  return apiRequest<DocumentActionResponse>(
    `/documents/${encodeURIComponent(documentId)}`,
    {
      method: "DELETE",
    }
  );
}

export function validateAttachments(
  documentIds: string[]
): Promise<AttachmentValidationResponse> {
  return apiRequest<AttachmentValidationResponse>("/documents/attachments/validate", {
    method: "POST",
    body: JSON.stringify({ document_ids: documentIds }),
  });
}

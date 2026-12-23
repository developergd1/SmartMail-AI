export type DocumentStatus =
  | "pending_upload"
  | "uploading"
  | "available"
  | "failed"
  | "rejected"
  | "deletion_pending"
  | "deleted";

export type DocumentUploadStatus =
  | "initiated"
  | "uploading"
  | "completed"
  | "failed"
  | "rejected";

export type CloudinaryResourceType = "image" | "raw";

export interface DocumentItem {
  id: string;
  workspace_id: string;
  owner_user_id: string;
  original_filename: string;
  file_extension: string;
  mime_type: string;
  file_size: number;
  storage_provider: string;
  cloudinary_asset_id: string | null;
  cloudinary_public_id: string;
  cloudinary_resource_type: CloudinaryResourceType;
  cloudinary_delivery_type: "authenticated";
  document_status: DocumentStatus;
  upload_status: DocumentUploadStatus;
  is_deleted: boolean;
  preview_supported: boolean;
  created_at: string;
  updated_at: string;
  deleted_at: string | null;
}

export interface DocumentConfig {
  cloudinary_configured: boolean;
  max_file_size_mb: number;
  max_files_per_upload: number;
  url_expiry_seconds: number;
  allowed_extensions: string[];
}

export interface SignedUploadParameters {
  upload_url: string;
  cloud_name: string;
  api_key: string;
  timestamp: number;
  signature: string;
  public_id: string;
  resource_type: CloudinaryResourceType;
  delivery_type: "authenticated";
  overwrite: boolean;
  unique_filename: boolean;
}

export interface DocumentUploadInitiateResponse {
  success: boolean;
  document_id: string;
  original_filename: string;
  file_extension: string;
  mime_type: string;
  upload_params: SignedUploadParameters;
}

export interface CloudinaryDirectUploadResult {
  asset_id?: string;
  public_id: string;
  version: number;
  signature: string;
  resource_type?: CloudinaryResourceType;
}

export interface DocumentListPagination {
  items: DocumentItem[];
  total: number;
  page: number;
  limit: number;
  total_pages: number;
}

export interface DocumentListResponse {
  success: boolean;
  data: DocumentListPagination;
}

export interface DocumentActionResponse {
  success: boolean;
  message: string;
  data: DocumentItem;
}

export interface DocumentPreviewData {
  document_id: string;
  original_filename: string;
  file_extension: string;
  mime_type: string;
  preview_supported: boolean;
  preview_kind: "image" | "pdf" | "text" | "unsupported";
  signed_url: string | null;
  expires_at: number | null;
  text_content: string | null;
  message: string | null;
}

export interface DocumentPreviewResponse {
  success: boolean;
  data: DocumentPreviewData;
}

export interface DocumentDownloadData {
  document_id: string;
  original_filename: string;
  mime_type: string;
  download_url: string;
  stream_path: string;
  expires_at: number;
}

export interface DocumentDownloadResponse {
  success: boolean;
  data: DocumentDownloadData;
}

export interface ValidatedAttachmentItem {
  document_id: string;
  original_filename: string;
  file_extension: string;
  mime_type: string;
  file_size: number;
  document_status: DocumentStatus;
}

export interface AttachmentValidationResponse {
  success: boolean;
  attachments: ValidatedAttachmentItem[];
}

export type LocalUploadState = "queued" | "uploading" | "completed" | "failed";

export interface LocalUploadQueueItem {
  localId: string;
  file: File;
  filename: string;
  fileSize: number;
  fileType: string;
  progress: number;
  status: LocalUploadState;
  error: string | null;
  uploadedDocument: DocumentItem | null;
}

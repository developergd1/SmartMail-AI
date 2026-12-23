# SmartMail AI — Cloudinary Setup Guide (Phase 5)

## 1. Required Backend Environment Variables

Add your Cloudinary configuration to `smartmail-ai/backend/.env` (never commit `.env` or place API secrets in `frontend/.env`):

```env
CLOUDINARY_CLOUD_NAME=sw5xd9qk
CLOUDINARY_API_KEY=396376183427136
CLOUDINARY_API_SECRET=<paste-your-cloudinary-api-secret-here>

# Upload & Delivery Limits
MAX_FILE_SIZE_MB=25
MAX_FILES_PER_UPLOAD=10
DOCUMENT_URL_EXPIRY_SECONDS=300
```

Alternatively, `CLOUDINARY_URL=cloudinary://396376183427136:<YOUR_API_SECRET>@sw5xd9qk` is also parsed if individual variables are omitted.

---

## 2. Python SDK Integration

The backend uses the official `cloudinary` Python package (`cloudinary.config(...)`, `cloudinary.utils.api_sign_request`, `verify_api_response_signature`, `private_download_url`, `cloudinary.api.resource`, `cloudinary.uploader.upload`, and `cloudinary.uploader.destroy`) with `secure=True` and `type="authenticated"`.

Do **not** install or use the Node.js/browser upload widget with unsigned upload presets for private user documents—SmartMail AI requires signed `authenticated` delivery.

---

## 3. Cloudinary Console Checklist (Important for PDF & Authenticated Delivery)

1. **API Credentials**: Retrieve your `API Secret` from **Cloudinary Console → Settings → API Keys** (`Cloud Name: sw5xd9qk`, `API Key: 396376183427136`).
2. **Allow PDF Delivery**:
   - In **Cloudinary Console → Settings → Security**, check **"Allow delivery of PDF and ZIP files"** if your account restricts PDF delivery under the `image` resource type by default.
   - **Important**: Enabling PDF delivery only permits Cloudinary to serve PDFs—it does **not** make PDFs private by itself. Privacy is enforced by uploading with `type="authenticated"` and generating short-lived signed URLs (`private_download_url` with `expires_at`) on the backend.
3. **Restrict Unsigned Uploads**: Keep unsigned upload presets disabled or ensure no unsigned preset allows public uploads into `smartmail-documents/`.
4. **Verify Startup**: Start FastAPI (`uvicorn app.main:app`) and confirm startup logs show `Cloudinary storage configured for cloud 'sw5xd9qk'.` and `GET /api/v1/documents/config` returns `"cloudinary_configured": true`.

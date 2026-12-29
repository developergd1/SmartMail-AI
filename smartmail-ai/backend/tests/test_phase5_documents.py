"""Phase 5 tests: Cloudinary integration, file validation, upload/preview/download/delete, attachments, and workspace isolation."""

import base64
import io
from types import SimpleNamespace
from unittest.mock import patch
import zipfile

import cloudinary.exceptions
from fastapi.testclient import TestClient
from pymongo.errors import PyMongoError

from app.core.config import get_settings
from app.core.database import db_manager
from app.models.collections import DOCUMENTS_COLLECTION, USERS_COLLECTION
from app.models.enums import DocumentStatus

STRONG_PW = "SmartMail#2026"

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPG_BYTES = b"\xff\xd8\xff\xe0" + b"\x00" * 64
PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF"
ENCRYPTED_PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<< /Encrypt 2 0 R >>\nendobj\n%%EOF"
RTF_BYTES = b"{\\rtf1\\ansi SmartMail RTF sample}"
TXT_BYTES = b"Hello SmartMail AI workspace document."
EXE_BYTES = b"MZ\x90\x00\x03\x00\x00\x00PE\x00\x00"
HTML_BYTES = b"<!DOCTYPE html><html><script>alert(1)</script></html>"


def _make_ooxml_bytes(kind: str) -> bytes:
    prefix_file = {
        "docx": "word/document.xml",
        "xlsx": "xl/workbook.xml",
        "pptx": "ppt/presentation.xml",
    }[kind]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", "<Types></Types>")
        zf.writestr(prefix_file, "<root/>")
    return buf.getvalue()


def _register_user(client: TestClient, *, full_name: str, email: str) -> dict:
    res = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": full_name,
            "email": email,
            "password": STRONG_PW,
            "confirm_password": STRONG_PW,
        },
    )
    assert res.status_code == 201
    data = res.json()
    db = db_manager.get_database()
    if db is not None:
        db[USERS_COLLECTION].update_one(
            {"_id": data["user"]["id"]},
            {"$set": {"approval_status": "approved"}},
        )
    return data


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _configure_dummy_cloudinary(monkeypatch, secret: str = "test_cloud_secret_123"):
    monkeypatch.setenv("CLOUDINARY_CLOUD_NAME", "sw5xd9qk")
    monkeypatch.setenv("CLOUDINARY_API_KEY", "396376183427136")
    monkeypatch.setenv("CLOUDINARY_API_SECRET", secret)
    monkeypatch.setenv("MAX_FILE_SIZE_MB", "5")
    monkeypatch.setenv("MAX_FILES_PER_UPLOAD", "3")
    get_settings.cache_clear()


def test_cloudinary_missing_secret_returns_503_and_blocks_uploads(client: TestClient, monkeypatch):
    monkeypatch.setenv("CLOUDINARY_API_SECRET", "")
    get_settings.cache_clear()

    user = _register_user(client, full_name="Alice Docs", email="alice.cfg@example.com")
    headers = _auth(user["access_token"])

    cfg = client.get("/api/v1/documents/config", headers=headers)
    assert cfg.status_code == 200
    assert cfg.json()["cloudinary_configured"] is False

    init = client.post(
        "/api/v1/documents/upload/initiate",
        headers=headers,
        json={"original_filename": "report.pdf", "file_size": len(PDF_BYTES), "mime_type": "application/pdf"},
    )
    assert init.status_code == 503
    assert "CLOUDINARY_API_SECRET" in init.json()["detail"]


def test_file_validation_allows_valid_formats_and_rejects_malicious_or_corrupt(
    client: TestClient, monkeypatch
):
    _configure_dummy_cloudinary(monkeypatch)
    user = _register_user(client, full_name="Validator User", email="val@example.com")
    headers = _auth(user["access_token"])

    def fake_upload(file_obj, **kwargs):
        data = file_obj.read()
        return {
            "asset_id": f"asset_{kwargs['public_id'][-6:]}",
            "public_id": kwargs["public_id"],
            "resource_type": kwargs["resource_type"],
            "type": kwargs["type"],
            "bytes": len(data),
            "version": 1,
        }

    with patch("app.services.cloudinary_storage_service.cloudinary.uploader.upload", side_effect=fake_upload):
        # 1. Standard PDF -> image + authenticated
        r_pdf = client.post(
            "/api/v1/documents/upload",
            headers=headers,
            files={"file": ("quarterly-report.pdf", PDF_BYTES, "application/pdf")},
        )
        assert r_pdf.status_code == 201
        assert r_pdf.json()["data"]["cloudinary_resource_type"] == "image"
        assert r_pdf.json()["data"]["cloudinary_delivery_type"] == "authenticated"

        # 2. Password-protected PDF -> raw + authenticated
        r_enc_pdf = client.post(
            "/api/v1/documents/upload",
            headers=headers,
            files={"file": ("secret.pdf", ENCRYPTED_PDF_BYTES, "application/pdf")},
        )
        assert r_enc_pdf.status_code == 201
        assert r_enc_pdf.json()["data"]["cloudinary_resource_type"] == "raw"
        assert r_enc_pdf.json()["data"]["preview_supported"] is False

        # 3. DOCX, XLSX, PPTX, PNG, JPG, TXT, RTF
        valid_samples = [
            ("doc.docx", _make_ooxml_bytes("docx"), "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "raw"),
            ("sheet.xlsx", _make_ooxml_bytes("xlsx"), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "raw"),
            ("deck.pptx", _make_ooxml_bytes("pptx"), "application/vnd.openxmlformats-officedocument.presentationml.presentation", "raw"),
            ("photo.png", PNG_BYTES, "image/png", "image"),
            ("photo.jpg", JPG_BYTES, "image/jpeg", "image"),
            ("notes.txt", TXT_BYTES, "text/plain", "raw"),
            ("memo.rtf", RTF_BYTES, "application/rtf", "raw"),
        ]
        for fname, content, mime, expected_rt in valid_samples:
            resp = client.post(
                "/api/v1/documents/upload",
                headers=headers,
                files={"file": (fname, content, mime)},
            )
            assert resp.status_code == 201, fname
            assert resp.json()["data"]["cloudinary_resource_type"] == expected_rt

    # Invalid uploads should all be rejected before touching Cloudinary.
    invalid_samples = [
        ("payload.exe", EXE_BYTES, "application/octet-stream", 400),
        ("disguised.pdf", EXE_BYTES, "application/pdf", 400),
        ("mismatch.pdf", PNG_BYTES, "application/pdf", 400),
        ("page.html", HTML_BYTES, "text/html", 400),
        ("scripted.txt", HTML_BYTES, "text/plain", 400),
        ("icon.svg", b"<svg></svg>", "image/svg+xml", 400),
        ("corrupt.docx", b"PK\x03\x04corrupted_zip", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", 400),
        ("empty.txt", b"", "text/plain", 400),
        ("../../etc/passwd.txt", TXT_BYTES, "text/plain", 400),
        ("huge.txt", b"A" * (6 * 1024 * 1024), "text/plain", 413),
    ]
    for fname, content, mime, expected_status in invalid_samples:
        resp = client.post(
            "/api/v1/documents/upload",
            headers=headers,
            files={"file": (fname, content, mime)},
        )
        assert resp.status_code == expected_status, f"Failed rejecting {fname}: {resp.text}"

    # Verify CRLF / null-byte header injection in JSON upload/initiate metadata is rejected.
    bad_crlf = client.post(
        "/api/v1/documents/upload/initiate",
        headers=headers,
        json={
            "original_filename": "bad\r\nheader.txt",
            "file_size": len(TXT_BYTES),
            "mime_type": "text/plain",
        },
    )
    assert bad_crlf.status_code == 400


def test_signed_direct_upload_verification_duplicate_rejection_and_spoof_cleanup(
    client: TestClient, monkeypatch, mock_db
):
    _configure_dummy_cloudinary(monkeypatch)
    user = _register_user(client, full_name="Direct User", email="direct@example.com")
    headers = _auth(user["access_token"])

    header_b64 = base64.b64encode(PDF_BYTES).decode("ascii")
    init_res = client.post(
        "/api/v1/documents/upload/initiate",
        headers=headers,
        json={
            "original_filename": "signed-contract.pdf",
            "file_size": len(PDF_BYTES),
            "mime_type": "application/pdf",
            "file_header_base64": header_b64,
        },
    )
    assert init_res.status_code == 201
    init_data = init_res.json()
    doc_id = init_data["document_id"]
    params = init_data["upload_params"]
    assert params["delivery_type"] == "authenticated"
    assert params["resource_type"] == "image"
    assert user["workspace"]["id"] in params["public_id"]
    assert "api_secret" not in str(init_data)

    # 1. Invalid upload signature must be rejected and mark document rejected.
    with patch(
        "app.services.cloudinary_storage_service.cloudinary.utils.verify_api_response_signature",
        return_value=False,
    ), patch(
        "app.services.cloudinary_storage_service.cloudinary.uploader.destroy",
        return_value={"result": "ok"},
    ) as mock_destroy:
        bad_complete = client.post(
            "/api/v1/documents/upload/complete",
            headers=headers,
            json={
                "document_id": doc_id,
                "cloudinary_public_id": params["public_id"],
                "version": 123,
                "signature": "bad_sig",
            },
        )
        assert bad_complete.status_code == 400
        assert mock_destroy.called

    # 2. Initiate a second valid flow and complete successfully.
    init2 = client.post(
        "/api/v1/documents/upload/initiate",
        headers=headers,
        json={
            "original_filename": "signed-contract.pdf",
            "file_size": len(PDF_BYTES),
            "mime_type": "application/pdf",
        },
    ).json()
    doc_id2 = init2["document_id"]
    pub2 = init2["upload_params"]["public_id"]

    with patch(
        "app.services.cloudinary_storage_service.cloudinary.utils.verify_api_response_signature",
        return_value=True,
    ), patch(
        "app.services.cloudinary_storage_service.cloudinary.api.resource",
        return_value={
            "asset_id": "cld_asset_999",
            "public_id": pub2,
            "resource_type": "image",
            "type": "authenticated",
            "bytes": len(PDF_BYTES),
        },
    ), patch(
        "app.services.cloudinary_storage_service.CloudinaryStorageService.fetch_asset_header",
        return_value=PDF_BYTES,
    ):
        ok_complete = client.post(
            "/api/v1/documents/upload/complete",
            headers=headers,
            json={
                "document_id": doc_id2,
                "cloudinary_public_id": pub2,
                "cloudinary_asset_id": "cld_asset_999",
                "version": 1700000000,
                "signature": "valid_sig",
            },
        )
        assert ok_complete.status_code == 200
        assert ok_complete.json()["data"]["document_status"] == "available"

        # Duplicate completion must be rejected cleanly.
        dup_complete = client.post(
            "/api/v1/documents/upload/complete",
            headers=headers,
            json={
                "document_id": doc_id2,
                "cloudinary_public_id": pub2,
                "version": 1700000000,
                "signature": "valid_sig",
            },
        )
        assert dup_complete.status_code == 409

    # Verify Dashboard overview reflects real available count (1) and keeps Phase 7/8 null.
    overview = client.get("/api/v1/dashboard/overview", headers=headers).json()
    assert overview["data"]["statistics"]["stored_documents"] == {"value": 1, "available": True}
    assert overview["data"]["statistics"]["total_emails_sent"] == {"value": None, "available": False}


def test_multiple_upload_partial_failure_and_mongodb_rollback(client: TestClient, monkeypatch):
    _configure_dummy_cloudinary(monkeypatch)
    user = _register_user(client, full_name="Batch User", email="batch@example.com")
    headers = _auth(user["access_token"])

    def fake_upload(file_obj, **kwargs):
        data = file_obj.read()
        return {
            "asset_id": f"asset_{kwargs['public_id'][-6:]}",
            "public_id": kwargs["public_id"],
            "resource_type": kwargs["resource_type"],
            "type": kwargs["type"],
            "bytes": len(data),
            "version": 1,
        }

    with patch("app.services.cloudinary_storage_service.cloudinary.uploader.upload", side_effect=fake_upload):
        batch = client.post(
            "/api/v1/documents/upload/multiple",
            headers=headers,
            files=[
                ("files", ("doc1.txt", TXT_BYTES, "text/plain")),
                ("files", ("bad.exe", EXE_BYTES, "application/octet-stream")),
                ("files", ("pic.png", PNG_BYTES, "image/png")),
            ],
        )
        assert batch.status_code == 201
        body = batch.json()
        assert body["total_files"] == 3
        assert body["uploaded_count"] == 2
        assert body["failed_count"] == 1
        assert body["success"] is False

        # Exceeding MAX_FILES_PER_UPLOAD (3) returns 400.
        too_many = client.post(
            "/api/v1/documents/upload/multiple",
            headers=headers,
            files=[("files", (f"f{i}.txt", TXT_BYTES, "text/plain")) for i in range(4)],
        )
        assert too_many.status_code == 400

    # MongoDB insert error after Cloudinary upload triggers compensating asset cleanup.
    with patch("app.services.cloudinary_storage_service.cloudinary.uploader.upload", side_effect=fake_upload), patch(
        "app.repositories.document_repository.DocumentRepository.create_document",
        side_effect=PyMongoError("write failed"),
    ), patch(
        "app.services.cloudinary_storage_service.cloudinary.uploader.destroy",
        return_value={"result": "ok"},
    ) as mock_rollback_destroy:
        res_fail = client.post(
            "/api/v1/documents/upload",
            headers=headers,
            files={"file": ("rollback.png", PNG_BYTES, "image/png")},
        )
        assert res_fail.status_code == 503
        assert mock_rollback_destroy.called


def test_listing_preview_download_delete_retry_and_attachments_with_workspace_isolation(
    client: TestClient, monkeypatch, mock_db
):
    _configure_dummy_cloudinary(monkeypatch)
    user_a = _register_user(client, full_name="User A", email="usera.docs@example.com")
    user_b = _register_user(client, full_name="User B", email="userb.docs@example.com")
    headers_a = _auth(user_a["access_token"])
    headers_b = _auth(user_b["access_token"])

    def fake_upload(file_obj, **kwargs):
        data = file_obj.read()
        return {
            "asset_id": f"asset_{kwargs['public_id'][-6:]}",
            "public_id": kwargs["public_id"],
            "resource_type": kwargs["resource_type"],
            "type": kwargs["type"],
            "bytes": len(data),
            "version": 1,
        }

    with patch("app.services.cloudinary_storage_service.cloudinary.uploader.upload", side_effect=fake_upload):
        a_pdf = client.post(
            "/api/v1/documents/upload",
            headers=headers_a,
            files={"file": ("alpha-brief.pdf", PDF_BYTES, "application/pdf")},
        ).json()["data"]
        a_txt = client.post(
            "/api/v1/documents/upload",
            headers=headers_a,
            files={"file": ("beta-notes.txt", TXT_BYTES, "text/plain")},
        ).json()["data"]
        a_docx = client.post(
            "/api/v1/documents/upload",
            headers=headers_a,
            files={
                "file": (
                    "gamma-contract.docx",
                    _make_ooxml_bytes("docx"),
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
            },
        ).json()["data"]
        b_doc = client.post(
            "/api/v1/documents/upload",
            headers=headers_b,
            files={"file": ("private-b.pdf", PDF_BYTES, "application/pdf")},
        ).json()["data"]

    # Search, filter, sort, pagination in Workspace A (never sees User B's docs).
    listed_a = client.get(
        "/api/v1/documents?search=beta&file_type=document&sort_by=filename&sort_order=asc&page=1&limit=5",
        headers=headers_a,
    )
    assert listed_a.status_code == 200
    assert listed_a.json()["data"]["total"] == 1
    assert listed_a.json()["data"]["items"][0]["id"] == a_txt["id"]

    all_a = client.get("/api/v1/documents", headers=headers_a).json()["data"]["items"]
    assert all(item["workspace_id"] == user_a["workspace"]["id"] for item in all_a)
    assert b_doc["id"] not in [item["id"] for item in all_a]

    # Preview: PDF signed URL, TXT safe text_content, DOCX unsupported message.
    pdf_prev = client.get(f"/api/v1/documents/{a_pdf['id']}/preview", headers=headers_a)
    assert pdf_prev.status_code == 200
    assert pdf_prev.json()["data"]["preview_supported"] is True
    assert pdf_prev.json()["data"]["preview_kind"] == "pdf"
    assert "expires_at=" in pdf_prev.json()["data"]["signed_url"]
    assert "type=authenticated" in pdf_prev.json()["data"]["signed_url"]

    docx_prev = client.get(f"/api/v1/documents/{a_docx['id']}/preview", headers=headers_a)
    assert docx_prev.status_code == 200
    assert docx_prev.json()["data"]["preview_supported"] is False
    assert docx_prev.json()["data"]["signed_url"] is None

    class _FakeStreamResp:
        status_code = 200

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def iter_bytes(self, _chunk_size):
            yield TXT_BYTES

    with patch("app.services.document_service.httpx.Client") as mock_httpx:
        mock_httpx.return_value.__enter__.return_value.stream.return_value = _FakeStreamResp()
        txt_prev = client.get(f"/api/v1/documents/{a_txt['id']}/preview", headers=headers_a)
        assert txt_prev.status_code == 200
        assert txt_prev.json()["data"]["preview_kind"] == "text"
        assert txt_prev.json()["data"]["text_content"] == TXT_BYTES.decode("utf-8")

    # Download JSON + streaming with sanitized original filename.
    dl_json = client.get(f"/api/v1/documents/{a_pdf['id']}/download", headers=headers_a)
    assert dl_json.status_code == 200
    assert dl_json.json()["data"]["original_filename"] == "alpha-brief.pdf"
    assert "attachment=1" in dl_json.json()["data"]["download_url"]

    fake_upstream = SimpleNamespace(
        status_code=200,
        iter_bytes=lambda _sz: iter([PDF_BYTES]),
        close=lambda: None,
    )
    with patch("app.services.document_service.httpx.Client") as mock_dl_client:
        mock_dl_client.return_value.build_request.return_value = object()
        mock_dl_client.return_value.send.return_value = fake_upstream
        stream_res = client.get(
            f"/api/v1/documents/{a_pdf['id']}/download?stream=true",
            headers=headers_a,
        )
        assert stream_res.status_code == 200
        assert 'filename="alpha-brief.pdf"' in stream_res.headers["content-disposition"]
        assert stream_res.content == PDF_BYTES

    # Cross-workspace isolation checks.
    assert client.get(f"/api/v1/documents/{b_doc['id']}", headers=headers_a).status_code == 404
    assert client.get(f"/api/v1/documents/{b_doc['id']}/preview", headers=headers_a).status_code == 404
    assert client.get(f"/api/v1/documents/{b_doc['id']}/download", headers=headers_a).status_code == 404
    assert client.delete(f"/api/v1/documents/{b_doc['id']}", headers=headers_a).status_code == 404

    # Attachment validation: valid A docs pass; User B's doc rejected.
    att_ok = client.post(
        "/api/v1/documents/attachments/validate",
        headers=headers_a,
        json={"document_ids": [a_pdf["id"], a_docx["id"]]},
    )
    assert att_ok.status_code == 200
    assert len(att_ok.json()["attachments"]) == 2

    att_cross = client.post(
        "/api/v1/documents/attachments/validate",
        headers=headers_a,
        json={"document_ids": [a_pdf["id"], b_doc["id"]]},
    )
    assert att_cross.status_code == 400

    # Deletion failure retains deletion_pending and blocks access until retry succeeds.
    with patch(
        "app.services.cloudinary_storage_service.cloudinary.uploader.destroy",
        side_effect=cloudinary.exceptions.Error("transient failure"),
    ):
        del_fail = client.delete(f"/api/v1/documents/{a_pdf['id']}", headers=headers_a)
        assert del_fail.status_code == 502

    pending_doc = mock_db[DOCUMENTS_COLLECTION].find_one({"_id": a_pdf["id"]})
    assert pending_doc["document_status"] == str(DocumentStatus.DELETION_PENDING)
    assert client.get(f"/api/v1/documents/{a_pdf['id']}/preview", headers=headers_a).status_code == 409
    assert client.post(
        "/api/v1/documents/attachments/validate",
        headers=headers_a,
        json={"document_ids": [a_pdf["id"]]},
    ).status_code == 400

    # Retry deletion succeeds cleanly; repeat delete returns 404.
    with patch(
        "app.services.cloudinary_storage_service.cloudinary.uploader.destroy",
        return_value={"result": "ok"},
    ):
        del_ok = client.delete(f"/api/v1/documents/{a_pdf['id']}", headers=headers_a)
        assert del_ok.status_code == 200
        assert del_ok.json()["data"]["is_deleted"] is True

        del_repeat = client.delete(f"/api/v1/documents/{a_pdf['id']}", headers=headers_a)
        assert del_repeat.status_code == 404

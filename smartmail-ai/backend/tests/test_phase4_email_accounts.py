"""Phase 4 tests: Gmail OAuth, Outlook OAuth, SMTP, encryption, token refresh, and workspace isolation."""

import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import os
import smtplib
from urllib.parse import parse_qs, urlparse
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.database import db_manager
from app.core.encryption import (
    CredentialEncryptionError,
    decrypt_credential,
    encrypt_credential,
)
from app.models.collections import (
    EMAIL_ACCOUNTS_COLLECTION,
    OAUTH_STATES_COLLECTION,
    USERS_COLLECTION,
)
from app.models.enums import EmailAccountStatus, EmailProvider
from app.services.oauth_providers import (
    OAuthAccountIdentity,
    OAuthProviderError,
    OAuthTokenBundle,
)
from app.services.token_manager import TokenManagerService
from app.utils.datetime import utc_now

STRONG_PW = "SmartMail#2026"


@pytest.fixture(autouse=True)
def configure_phase4_env(monkeypatch):
    """Ensure deterministic OAuth and AES-256-GCM test settings without real secrets."""
    test_key = base64.urlsafe_b64encode(b"0123456789abcdef0123456789abcdef").decode("ascii")
    monkeypatch.setenv("EMAIL_CREDENTIAL_ENCRYPTION_KEY", test_key)
    monkeypatch.setenv("EMAIL_CREDENTIAL_KEY_VERSION", "v1")
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "test-google-client-id")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "test-google-secret")
    monkeypatch.setenv("MICROSOFT_CLIENT_ID", "test-ms-client-id")
    monkeypatch.setenv("MICROSOFT_CLIENT_SECRET", "test-ms-secret")
    monkeypatch.setenv("MICROSOFT_TENANT_ID", "common")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _register_user(client: TestClient, *, full_name: str, email: str):
    res = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": full_name,
            "email": email,
            "password": STRONG_PW,
            "confirm_password": STRONG_PW,
        },
    ).json()
    db = db_manager.get_database()
    if db is not None and "user" in res:
        db[USERS_COLLECTION].update_one(
            {"_id": res["user"]["id"]},
            {"$set": {"approval_status": "approved"}},
        )
    return res


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _extract_query(url: str) -> dict[str, list[str]]:
    return parse_qs(urlparse(url).query)


# ---------------------------------------------------------------------------
# A. Credential Encryption Security Tests
# ---------------------------------------------------------------------------


def test_aes256_gcm_encryption_workspace_binding_and_invalid_key(monkeypatch):
    encrypted = encrypt_credential(
        "ya29.super-secret-token",
        workspace_id="ws-a",
        provider="gmail",
    )
    assert encrypted.startswith("v1:")
    assert "super-secret-token" not in encrypted

    assert (
        decrypt_credential(encrypted, workspace_id="ws-a", provider="gmail")
        == "ya29.super-secret-token"
    )

    # Cross-workspace or cross-provider decryption must fail AAD tag verification.
    with pytest.raises(CredentialEncryptionError):
        decrypt_credential(encrypted, workspace_id="ws-b", provider="gmail")
    with pytest.raises(CredentialEncryptionError):
        decrypt_credential(encrypted, workspace_id="ws-a", provider="outlook")

    # Missing or invalid encryption key fails safely.
    monkeypatch.setenv("EMAIL_CREDENTIAL_ENCRYPTION_KEY", "too-short")
    get_settings.cache_clear()
    with pytest.raises(CredentialEncryptionError):
        encrypt_credential("secret", workspace_id="ws-a", provider="smtp")


# ---------------------------------------------------------------------------
# B. Gmail OAuth 2.0 + PKCE Tests
# ---------------------------------------------------------------------------


def test_gmail_oauth_flow_cancellation_reconnection_and_refresh_preservation(
    client: TestClient, mock_db, caplog
):
    user = _register_user(client, full_name="Alice", email="alice@example.com")
    token = user["access_token"]
    ws_id = user["workspace"]["id"]

    # 1. Generate authorization URL with PKCE + state.
    connect_res = client.get(
        "/api/v1/email-accounts/gmail/connect",
        headers=_auth_header(token),
    )
    assert connect_res.status_code == 200
    auth_url = connect_res.json()["authorization_url"]
    query = _extract_query(auth_url)
    assert query["code_challenge_method"] == ["S256"]
    assert "https://www.googleapis.com/auth/gmail.send" in query["scope"][0]
    state_1 = query["state"][0]

    # 2. Invalid state rejected cleanly without creating an account.
    bad_state_cb = client.get(
        "/api/v1/email-accounts/gmail/callback?state=invalid-state&code=abc",
        follow_redirects=False,
    )
    assert bad_state_cb.status_code == 302
    assert "status=error" in bad_state_cb.headers["location"]
    assert mock_db[EMAIL_ACCOUNTS_COLLECTION].count_documents({}) == 0

    # 3. User cancellation handled cleanly and consumes single-use state.
    cancel_cb = client.get(
        f"/api/v1/email-accounts/gmail/callback?state={state_1}&error=access_denied",
        follow_redirects=False,
    )
    assert cancel_cb.status_code == 302
    assert "status=error" in cancel_cb.headers["location"]
    assert "cancelled" in cancel_cb.headers["location"].lower()

    # Replaying consumed state fails.
    replay_cb = client.get(
        f"/api/v1/email-accounts/gmail/callback?state={state_1}&code=valid-code",
        follow_redirects=False,
    )
    assert replay_cb.status_code == 302
    assert "status=error" in replay_cb.headers["location"]

    # 4. Missing code handled cleanly.
    state_2 = _extract_query(
        client.get(
            "/api/v1/email-accounts/gmail/connect", headers=_auth_header(token)
        ).json()["authorization_url"]
    )["state"][0]
    no_code_cb = client.get(
        f"/api/v1/email-accounts/gmail/callback?state={state_2}",
        follow_redirects=False,
    )
    assert no_code_cb.status_code == 302
    assert "status=error" in no_code_cb.headers["location"]

    # 5. Missing refresh token on initial connection is rejected.
    state_3 = _extract_query(
        client.get(
            "/api/v1/email-accounts/gmail/connect", headers=_auth_header(token)
        ).json()["authorization_url"]
    )["state"][0]
    with (
        patch(
            "app.services.oauth_providers.GmailOAuthClient.exchange_code",
            return_value=OAuthTokenBundle(
                access_token="access-no-refresh",
                refresh_token=None,
                expires_in=3600,
                scopes=["openid", "email"],
            ),
        ),
        patch(
            "app.services.oauth_providers.GmailOAuthClient.fetch_identity",
            return_value=OAuthAccountIdentity(
                email_address="alice.gmail@gmail.com",
                display_name="Alice Gmail",
            ),
        ),
    ):
        missing_ref_cb = client.get(
            f"/api/v1/email-accounts/gmail/callback?state={state_3}&code=code-3",
            follow_redirects=False,
        )
    assert missing_ref_cb.status_code == 302
    assert "status=error" in missing_ref_cb.headers["location"]
    assert mock_db[EMAIL_ACCOUNTS_COLLECTION].count_documents({}) == 0

    # 6. Successful Gmail OAuth connection encrypts tokens and updates dashboard.
    state_4 = _extract_query(
        client.get(
            "/api/v1/email-accounts/gmail/connect", headers=_auth_header(token)
        ).json()["authorization_url"]
    )["state"][0]
    with (
        patch(
            "app.services.oauth_providers.GmailOAuthClient.exchange_code",
            return_value=OAuthTokenBundle(
                access_token="gmail-access-secret-1",
                refresh_token="gmail-refresh-secret-1",
                expires_in=3600,
                scopes=["openid", "email", "https://www.googleapis.com/auth/gmail.send"],
            ),
        ),
        patch(
            "app.services.oauth_providers.GmailOAuthClient.fetch_identity",
            return_value=OAuthAccountIdentity(
                email_address="alice.gmail@gmail.com",
                display_name="Alice Gmail",
            ),
        ),
    ):
        ok_cb = client.get(
            f"/api/v1/email-accounts/gmail/callback?state={state_4}&code=code-4",
            follow_redirects=False,
        )
    assert ok_cb.status_code == 302
    assert "status=connected" in ok_cb.headers["location"]
    assert "provider=gmail" in ok_cb.headers["location"]

    stored = mock_db[EMAIL_ACCOUNTS_COLLECTION].find_one({"workspace_id": ws_id})
    assert stored is not None
    assert stored["encrypted_access_token"] != "gmail-access-secret-1"
    assert stored["encrypted_refresh_token"] != "gmail-refresh-secret-1"
    assert "gmail-access-secret-1" not in caplog.text
    assert "gmail-refresh-secret-1" not in caplog.text

    # API list must never leak encrypted or raw tokens.
    listed = client.get("/api/v1/email-accounts", headers=_auth_header(token))
    assert listed.status_code == 200
    assert len(listed.json()["data"]) == 1
    assert "encrypted_access_token" not in listed.text
    assert "gmail-access-secret-1" not in listed.text

    # 7. Reconnecting without a new refresh token preserves existing refresh token!
    state_5 = _extract_query(
        client.get(
            "/api/v1/email-accounts/gmail/connect", headers=_auth_header(token)
        ).json()["authorization_url"]
    )["state"][0]
    with (
        patch(
            "app.services.oauth_providers.GmailOAuthClient.exchange_code",
            return_value=OAuthTokenBundle(
                access_token="gmail-access-secret-2",
                refresh_token=None,
                expires_in=3600,
                scopes=["openid", "email"],
            ),
        ),
        patch(
            "app.services.oauth_providers.GmailOAuthClient.fetch_identity",
            return_value=OAuthAccountIdentity(
                email_address="alice.gmail@gmail.com",
                display_name="Alice Gmail Updated",
            ),
        ),
    ):
        reconnect_cb = client.get(
            f"/api/v1/email-accounts/gmail/callback?state={state_5}&code=code-5",
            follow_redirects=False,
        )
    assert reconnect_cb.status_code == 302
    assert "status=connected" in reconnect_cb.headers["location"]
    assert mock_db[EMAIL_ACCOUNTS_COLLECTION].count_documents({"workspace_id": ws_id}) == 1
    reconnected_doc = mock_db[EMAIL_ACCOUNTS_COLLECTION].find_one({"_id": stored["_id"]})
    assert (
        decrypt_credential(
            reconnected_doc["encrypted_refresh_token"],
            workspace_id=ws_id,
            provider="gmail",
        )
        == "gmail-refresh-secret-1"
    )

    # 8. Expired code error from Google handled cleanly.
    state_6 = _extract_query(
        client.get(
            "/api/v1/email-accounts/gmail/connect", headers=_auth_header(token)
        ).json()["authorization_url"]
    )["state"][0]
    with patch(
        "app.services.oauth_providers.GmailOAuthClient.exchange_code",
        side_effect=OAuthProviderError("Authorization code expired", error_code="invalid_grant", is_revoked=True),
    ):
        exp_cb = client.get(
            f"/api/v1/email-accounts/gmail/callback?state={state_6}&code=expired-code",
            follow_redirects=False,
        )
    assert exp_cb.status_code == 302
    assert "status=error" in exp_cb.headers["location"]


# ---------------------------------------------------------------------------
# C. Outlook OAuth 2.0 + Microsoft Graph + Token Refresh Tests
# ---------------------------------------------------------------------------


def test_outlook_oauth_token_refresh_and_revoked_grant(client: TestClient, mock_db):
    user = _register_user(client, full_name="Bob", email="bob@example.com")
    token = user["access_token"]
    ws_id = user["workspace"]["id"]

    connect_res = client.get(
        "/api/v1/email-accounts/outlook/connect",
        headers=_auth_header(token),
    )
    assert connect_res.status_code == 200
    auth_url = connect_res.json()["authorization_url"]
    query = _extract_query(auth_url)
    assert "login.microsoftonline.com" in auth_url
    assert query["code_challenge_method"] == ["S256"]
    assert "Mail.Send" in query["scope"][0]
    state = query["state"][0]

    with (
        patch(
            "app.services.oauth_providers.OutlookOAuthClient.exchange_code",
            return_value=OAuthTokenBundle(
                access_token="ms-access-1",
                refresh_token="ms-refresh-1",
                expires_in=60,  # Already within 120s near-expiry buffer -> triggers refresh
                scopes=["User.Read", "Mail.Send", "offline_access"],
            ),
        ),
        patch(
            "app.services.oauth_providers.OutlookOAuthClient.fetch_identity",
            return_value=OAuthAccountIdentity(
                email_address="bob.work@outlook.com",
                display_name="Bob Work",
            ),
        ),
    ):
        cb = client.get(
            f"/api/v1/email-accounts/outlook/callback?state={state}&code=ms-code-1",
            follow_redirects=False,
        )
    assert cb.status_code == 302
    assert "status=connected" in cb.headers["location"]

    acc = client.get("/api/v1/email-accounts", headers=_auth_header(token)).json()["data"][0]
    acc_id = acc["id"]

    # Force expired timestamp and test concurrent refresh locking + token rotation.
    mock_db[EMAIL_ACCOUNTS_COLLECTION].update_one(
        {"_id": acc_id},
        {"$set": {"token_expires_at": utc_now() - timedelta(minutes=5)}},
    )

    refresh_mock = MagicMock(
        return_value=OAuthTokenBundle(
            access_token="ms-access-refreshed",
            refresh_token="ms-refresh-2",
            expires_in=3600,
            scopes=["User.Read", "Mail.Send"],
        )
    )
    tm = TokenManagerService(mock_db)
    with patch.object(tm.outlook_client, "refresh_access_token", refresh_mock):
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(
                pool.map(
                    lambda _: tm.get_valid_access_token(
                        workspace_id=ws_id, account_id=acc_id
                    ),
                    range(4),
                )
            )
    assert all(tok == "ms-access-refreshed" for tok in results)
    # Lock ensures provider refresh is called only once despite 4 concurrent callers.
    assert refresh_mock.call_count == 1

    # Revoked refresh token marks account as reconnect_required.
    mock_db[EMAIL_ACCOUNTS_COLLECTION].update_one(
        {"_id": acc_id},
        {"$set": {"token_expires_at": utc_now() - timedelta(minutes=5)}},
    )
    with patch(
        "app.services.oauth_providers.OutlookOAuthClient.refresh_access_token",
        side_effect=OAuthProviderError("Token revoked", error_code="invalid_grant", is_revoked=True),
    ):
        val_res = client.post(
            f"/api/v1/email-accounts/{acc_id}/validate",
            headers=_auth_header(token),
        )
    assert val_res.status_code == 400
    updated_acc = client.get(
        f"/api/v1/email-accounts/{acc_id}", headers=_auth_header(token)
    ).json()["data"]
    assert updated_acc["account_status"] == EmailAccountStatus.RECONNECT_REQUIRED


# ---------------------------------------------------------------------------
# D. Custom SMTP Tests (SSL/TLS, STARTTLS, Errors, Never Sends Email)
# ---------------------------------------------------------------------------


def test_smtp_test_connect_validation_and_disconnect(client: TestClient, mock_db, caplog):
    user = _register_user(client, full_name="Clara", email="clara@example.com")
    token = user["access_token"]
    ws_id = user["workspace"]["id"]

    # Invalid port rejected by Pydantic.
    bad_port = client.post(
        "/api/v1/email-accounts/smtp/test",
        headers=_auth_header(token),
        json={
            "email_address": "clara@company.org",
            "smtp_host": "smtp.company.org",
            "smtp_port": 70000,
            "smtp_username": "clara@company.org",
            "smtp_password": "secret-smtp-password",
            "smtp_encryption": "starttls",
        },
    )
    assert bad_port.status_code == 422

    # Authentication error handled cleanly.
    with patch(
        "smtplib.SMTP",
        side_effect=smtplib.SMTPAuthenticationError(535, b"Invalid login"),
    ):
        auth_fail = client.post(
            "/api/v1/email-accounts/smtp/test",
            headers=_auth_header(token),
            json={
                "email_address": "clara@company.org",
                "smtp_host": "smtp.company.org",
                "smtp_port": 587,
                "smtp_username": "clara@company.org",
                "smtp_password": "wrong-smtp-password",
                "smtp_encryption": "starttls",
            },
        )
    assert auth_fail.status_code == 400
    assert "authentication failed" in auth_fail.json()["detail"].lower()

    # Connection timeout handled cleanly.
    with patch("smtplib.SMTP_SSL", side_effect=TimeoutError("timed out")):
        timeout_fail = client.post(
            "/api/v1/email-accounts/smtp/test",
            headers=_auth_header(token),
            json={
                "email_address": "clara@company.org",
                "smtp_host": "smtp.company.org",
                "smtp_port": 465,
                "smtp_username": "clara@company.org",
                "smtp_password": "secret-smtp-password",
                "smtp_encryption": "ssl_tls",
            },
        )
    assert timeout_fail.status_code == 400
    assert "timed out" in timeout_fail.json()["detail"].lower()

    # Valid STARTTLS test succeeds and NEVER calls sendmail / send_message.
    mock_smtp_instance = MagicMock()
    with patch("smtplib.SMTP", return_value=mock_smtp_instance) as smtp_cls:
        ok_test = client.post(
            "/api/v1/email-accounts/smtp/test",
            headers=_auth_header(token),
            json={
                "email_address": "clara@company.org",
                "smtp_host": "smtp.company.org",
                "smtp_port": 587,
                "smtp_username": "clara@company.org",
                "smtp_password": "secret-smtp-password",
                "smtp_encryption": "starttls",
            },
        )
    assert ok_test.status_code == 200
    smtp_cls.assert_called_once()
    mock_smtp_instance.starttls.assert_called_once()
    mock_smtp_instance.login.assert_called_once_with("clara@company.org", "secret-smtp-password")
    mock_smtp_instance.quit.assert_called_once()
    mock_smtp_instance.sendmail.assert_not_called()
    mock_smtp_instance.send_message.assert_not_called()

    # Valid SSL/TLS connect encrypts password and updates Dashboard count.
    mock_ssl_instance = MagicMock()
    with patch("smtplib.SMTP_SSL", return_value=mock_ssl_instance):
        conn_res = client.post(
            "/api/v1/email-accounts/smtp/connect",
            headers=_auth_header(token),
            json={
                "display_name": "Clara Domain Mail",
                "email_address": "Clara@Company.org",
                "smtp_host": "smtp.company.org",
                "smtp_port": 465,
                "smtp_username": "clara@company.org",
                "smtp_password": "secret-smtp-password",
                "smtp_encryption": "ssl_tls",
            },
        )
    assert conn_res.status_code == 201
    acc_data = conn_res.json()["data"]
    assert acc_data["email_address"] == "clara@company.org"
    assert acc_data["account_status"] == "connected"
    assert "secret-smtp-password" not in conn_res.text
    assert "secret-smtp-password" not in caplog.text

    stored = mock_db[EMAIL_ACCOUNTS_COLLECTION].find_one({"_id": acc_data["id"]})
    assert stored["encrypted_smtp_password"] != "secret-smtp-password"
    assert (
        decrypt_credential(
            stored["encrypted_smtp_password"], workspace_id=ws_id, provider="smtp"
        )
        == "secret-smtp-password"
    )

    # Duplicate active SMTP connection blocked with 409.
    with patch("smtplib.SMTP_SSL", return_value=mock_ssl_instance):
        dup = client.post(
            "/api/v1/email-accounts/smtp/connect",
            headers=_auth_header(token),
            json={
                "display_name": "Duplicate",
                "email_address": "clara@company.org",
                "smtp_host": "smtp.company.org",
                "smtp_port": 465,
                "smtp_username": "clara@company.org",
                "smtp_password": "secret-smtp-password",
                "smtp_encryption": "ssl_tls",
            },
        )
    assert dup.status_code == 409

    # Dashboard overview reflects 1 connected account.
    ov = client.get("/api/v1/dashboard/overview", headers=_auth_header(token)).json()
    assert ov["data"]["statistics"]["connected_accounts"] == {
        "value": 1,
        "available": True,
    }

    # Disconnect wipes encrypted password and drops dashboard count to 0.
    disc = client.delete(
        f"/api/v1/email-accounts/{acc_data['id']}",
        headers=_auth_header(token),
    )
    assert disc.status_code == 200
    assert disc.json()["data"]["account_status"] == "disconnected"
    wiped = mock_db[EMAIL_ACCOUNTS_COLLECTION].find_one({"_id": acc_data["id"]})
    assert wiped["encrypted_smtp_password"] is None

    # Disconnected account cannot be validated.
    assert (
        client.post(
            f"/api/v1/email-accounts/{acc_data['id']}/validate",
            headers=_auth_header(token),
        ).status_code
        == 400
    )

    ov_after = client.get("/api/v1/dashboard/overview", headers=_auth_header(token)).json()
    assert ov_after["data"]["statistics"]["connected_accounts"] == {
        "value": 0,
        "available": True,
    }


# ---------------------------------------------------------------------------
# E. Multiple Providers & Cross-User Workspace Isolation Tests
# ---------------------------------------------------------------------------


def test_multiple_accounts_and_workspace_isolation(client: TestClient):
    user_a = _register_user(client, full_name="User A", email="usera@example.com")
    user_b = _register_user(client, full_name="User B", email="userb@example.com")
    token_a = user_a["access_token"]
    token_b = user_b["access_token"]
    ws_b = user_b["workspace"]["id"]

    # User A connects 2 SMTP accounts + 1 Gmail account.
    with patch("smtplib.SMTP", return_value=MagicMock()):
        acc_a1 = client.post(
            "/api/v1/email-accounts/smtp/connect",
            headers=_auth_header(token_a),
            json={
                "display_name": "A SMTP 1",
                "email_address": "a1@domain.com",
                "smtp_host": "smtp.domain.com",
                "smtp_port": 587,
                "smtp_username": "a1@domain.com",
                "smtp_password": "pw1",
                "smtp_encryption": "starttls",
            },
        ).json()["data"]
        acc_a2 = client.post(
            "/api/v1/email-accounts/smtp/connect",
            headers=_auth_header(token_a),
            json={
                "display_name": "A SMTP 2",
                "email_address": "a2@domain.com",
                "smtp_host": "smtp.domain.com",
                "smtp_port": 587,
                "smtp_username": "a2@domain.com",
                "smtp_password": "pw2",
                "smtp_encryption": "starttls",
            },
        ).json()["data"]

    state_a = _extract_query(
        client.get(
            "/api/v1/email-accounts/gmail/connect", headers=_auth_header(token_a)
        ).json()["authorization_url"]
    )["state"][0]
    with (
        patch(
            "app.services.oauth_providers.GmailOAuthClient.exchange_code",
            return_value=OAuthTokenBundle("ga-tok", "gr-tok", 3600, ["openid"]),
        ),
        patch(
            "app.services.oauth_providers.GmailOAuthClient.fetch_identity",
            return_value=OAuthAccountIdentity("shared@gmail.com", "User A Gmail"),
        ),
    ):
        client.get(
            f"/api/v1/email-accounts/gmail/callback?state={state_a}&code=ca",
            follow_redirects=False,
        )

    # User B connects an Outlook account AND can independently connect the same SMTP email if needed.
    state_b = _extract_query(
        client.get(
            "/api/v1/email-accounts/outlook/connect", headers=_auth_header(token_b)
        ).json()["authorization_url"]
    )["state"][0]
    with (
        patch(
            "app.services.oauth_providers.OutlookOAuthClient.exchange_code",
            return_value=OAuthTokenBundle("oa-tok", "or-tok", 3600, ["User.Read"]),
        ),
        patch(
            "app.services.oauth_providers.OutlookOAuthClient.fetch_identity",
            return_value=OAuthAccountIdentity("bob@outlook.com", "User B Outlook"),
        ),
    ):
        client.get(
            f"/api/v1/email-accounts/outlook/callback?state={state_b}&code=cb",
            follow_redirects=False,
        )

    list_a = client.get("/api/v1/email-accounts", headers=_auth_header(token_a)).json()["data"]
    list_b = client.get("/api/v1/email-accounts", headers=_auth_header(token_b)).json()["data"]
    assert len(list_a) == 3
    assert len(list_b) == 1
    acc_b_id = list_b[0]["id"]

    # User A cannot view, validate, or disconnect User B's account (even with forged workspace_id).
    assert (
        client.get(
            f"/api/v1/email-accounts/{acc_b_id}?workspace_id={ws_b}",
            headers=_auth_header(token_a),
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/email-accounts/{acc_b_id}/validate",
            headers=_auth_header(token_a),
        ).status_code
        == 404
    )
    assert (
        client.delete(
            f"/api/v1/email-accounts/{acc_b_id}",
            headers=_auth_header(token_a),
        ).status_code
        == 404
    )

    # Disconnecting one of User A's accounts leaves User A's other 2 accounts untouched.
    client.delete(
        f"/api/v1/email-accounts/{acc_a1['id']}", headers=_auth_header(token_a)
    )
    ov_a = client.get("/api/v1/dashboard/overview", headers=_auth_header(token_a)).json()
    assert ov_a["data"]["statistics"]["connected_accounts"]["value"] == 2
    assert (
        client.get(
            f"/api/v1/email-accounts/{acc_a2['id']}", headers=_auth_header(token_a)
        ).json()["data"]["account_status"]
        == "connected"
    )

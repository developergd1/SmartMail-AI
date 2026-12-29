"""Google (Gmail) and Microsoft (Outlook) OAuth 2.0 + PKCE provider clients."""

import base64
from dataclasses import dataclass
import hashlib
import secrets
from urllib.parse import urlencode

import httpx
from fastapi import HTTPException, status

from app.core.config import get_settings

GMAIL_SCOPES = [
    "openid",
    "email",
    "profile",
    "https://www.googleapis.com/auth/gmail.send",
]

OUTLOOK_SCOPES = [
    "openid",
    "profile",
    "email",
    "offline_access",
    "User.Read",
    "Mail.Send",
]


class OAuthProviderError(Exception):
    """Structured error raised when an OAuth provider call fails."""

    def __init__(self, message: str, *, error_code: str = "oauth_error", is_revoked: bool = False) -> None:
        super().__init__(message)
        self.error_code = error_code
        self.is_revoked = is_revoked


@dataclass
class OAuthTokenBundle:
    """Tokens returned by an OAuth token exchange or refresh."""

    access_token: str
    refresh_token: str | None
    expires_in: int | None
    scopes: list[str]


@dataclass
class OAuthAccountIdentity:
    """Authenticated user identity retrieved from provider userinfo/Graph API."""

    email_address: str
    display_name: str


def generate_pkce_pair() -> tuple[str, str]:
    """Generate a cryptographically secure PKCE (code_verifier, S256 code_challenge) pair."""
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    return verifier, challenge


def _parse_oauth_error(response: httpx.Response, default_message: str) -> OAuthProviderError:
    error_code = "oauth_error"
    message = default_message
    try:
        payload = response.json()
        if isinstance(payload, dict):
            error_code = str(payload.get("error") or error_code)
            desc = payload.get("error_description") or payload.get("message")
            if isinstance(desc, str) and desc.strip():
                message = desc.strip()
    except ValueError:
        pass

    is_revoked = error_code in {"invalid_grant", "invalid_token", "interaction_required"}
    return OAuthProviderError(message, error_code=error_code, is_revoked=is_revoked)


class GmailOAuthClient:
    """Google OAuth 2.0 Authorization Code + PKCE client for Gmail."""

    AUTH_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
    TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
    USERINFO_ENDPOINT = "https://openidconnect.googleapis.com/v1/userinfo"
    REVOKE_ENDPOINT = "https://oauth2.googleapis.com/revoke"

    def _require_configured(self) -> tuple[str, str, str]:
        settings = get_settings()
        if not settings.google_client_id or not settings.google_client_secret:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Google OAuth is not configured. Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET.",
            )
        return (
            settings.google_client_id,
            settings.google_client_secret,
            settings.google_redirect_uri,
        )

    def build_authorization_url(self, *, state: str, code_challenge: str) -> tuple[str, str]:
        client_id, _, redirect_uri = self._require_configured()
        params = {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": " ".join(GMAIL_SCOPES),
            "access_type": "offline",
            "prompt": "consent",
            "include_granted_scopes": "true",
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        }
        return f"{self.AUTH_ENDPOINT}?{urlencode(params)}", redirect_uri

    def exchange_code(self, *, code: str, code_verifier: str, redirect_uri: str) -> OAuthTokenBundle:
        client_id, client_secret, _ = self._require_configured()
        try:
            with httpx.Client(timeout=10.0) as client:
                response = client.post(
                    self.TOKEN_ENDPOINT,
                    data={
                        "client_id": client_id,
                        "client_secret": client_secret,
                        "code": code,
                        "code_verifier": code_verifier,
                        "redirect_uri": redirect_uri,
                        "grant_type": "authorization_code",
                    },
                )
        except httpx.HTTPError as exc:
            raise OAuthProviderError("Unable to reach Google OAuth server.", error_code="network_error") from exc

        if response.status_code != 200:
            raise _parse_oauth_error(response, "Failed to exchange Google authorization code.")

        data = response.json()
        access_token = data.get("access_token")
        if not access_token:
            raise OAuthProviderError("Google OAuth response missing access token.", error_code="missing_token")

        scope_str = str(data.get("scope") or " ".join(GMAIL_SCOPES))
        return OAuthTokenBundle(
            access_token=access_token,
            refresh_token=data.get("refresh_token"),
            expires_in=int(data["expires_in"]) if data.get("expires_in") is not None else None,
            scopes=scope_str.split(),
        )

    def fetch_identity(self, access_token: str) -> OAuthAccountIdentity:
        try:
            with httpx.Client(timeout=10.0) as client:
                response = client.get(
                    self.USERINFO_ENDPOINT,
                    headers={"Authorization": f"Bearer {access_token}"},
                )
        except httpx.HTTPError as exc:
            raise OAuthProviderError("Unable to fetch Google account identity.", error_code="network_error") from exc

        if response.status_code != 200:
            raise _parse_oauth_error(response, "Failed to verify Google account identity.")

        data = response.json()
        email = str(data.get("email") or "").strip().lower()
        if not email:
            raise OAuthProviderError("Google account email was not returned.", error_code="missing_email")
        if data.get("email_verified") is False:
            raise OAuthProviderError("Google account email is not verified.", error_code="unverified_email")
        display_name = str(data.get("name") or email).strip()
        return OAuthAccountIdentity(email_address=email, display_name=display_name)

    def refresh_access_token(self, refresh_token: str) -> OAuthTokenBundle:
        client_id, client_secret, _ = self._require_configured()
        try:
            with httpx.Client(timeout=10.0) as client:
                response = client.post(
                    self.TOKEN_ENDPOINT,
                    data={
                        "client_id": client_id,
                        "client_secret": client_secret,
                        "refresh_token": refresh_token,
                        "grant_type": "refresh_token",
                    },
                )
        except httpx.HTTPError as exc:
            raise OAuthProviderError("Unable to reach Google token endpoint.", error_code="network_error") from exc

        if response.status_code != 200:
            raise _parse_oauth_error(response, "Failed to refresh Google access token.")

        data = response.json()
        access_token = data.get("access_token")
        if not access_token:
            raise OAuthProviderError("Google refresh response missing access token.", error_code="missing_token")

        return OAuthTokenBundle(
            access_token=access_token,
            refresh_token=data.get("refresh_token"),
            expires_in=int(data["expires_in"]) if data.get("expires_in") is not None else None,
            scopes=str(data.get("scope") or "").split(),
        )

    def revoke_token(self, token: str) -> bool:
        try:
            with httpx.Client(timeout=6.0) as client:
                response = client.post(self.REVOKE_ENDPOINT, params={"token": token})
                return response.status_code in {200, 400}
        except httpx.HTTPError:
            return False


class OutlookOAuthClient:
    """Microsoft OAuth 2.0 Authorization Code + PKCE client using Microsoft Graph."""

    GRAPH_ME_ENDPOINT = "https://graph.microsoft.com/v1.0/me"

    def _require_configured(self) -> tuple[str, str, str, str]:
        settings = get_settings()
        if not settings.microsoft_client_id or not settings.microsoft_client_secret:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Microsoft OAuth is not configured. Set MICROSOFT_CLIENT_ID and MICROSOFT_CLIENT_SECRET.",
            )
        return (
            settings.microsoft_client_id,
            settings.microsoft_client_secret,
            settings.microsoft_tenant_id,
            settings.microsoft_redirect_uri,
        )

    @staticmethod
    def _auth_endpoint(tenant_id: str) -> str:
        return f"https://login.microsoftonline.com/{tenant_id}/oauth2/v2.0/authorize"

    @staticmethod
    def _token_endpoint(tenant_id: str) -> str:
        return f"https://login.microsoftonline.com/{tenant_id}/oauth2/v2.0/token"

    def build_authorization_url(self, *, state: str, code_challenge: str) -> tuple[str, str]:
        client_id, _, tenant_id, redirect_uri = self._require_configured()
        params = {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "response_mode": "query",
            "scope": " ".join(OUTLOOK_SCOPES),
            "prompt": "select_account",
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        }
        return f"{self._auth_endpoint(tenant_id)}?{urlencode(params)}", redirect_uri

    def exchange_code(self, *, code: str, code_verifier: str, redirect_uri: str) -> OAuthTokenBundle:
        client_id, client_secret, tenant_id, _ = self._require_configured()
        try:
            with httpx.Client(timeout=10.0) as client:
                response = client.post(
                    self._token_endpoint(tenant_id),
                    data={
                        "client_id": client_id,
                        "client_secret": client_secret,
                        "code": code,
                        "code_verifier": code_verifier,
                        "redirect_uri": redirect_uri,
                        "grant_type": "authorization_code",
                        "scope": " ".join(OUTLOOK_SCOPES),
                    },
                )
        except httpx.HTTPError as exc:
            raise OAuthProviderError("Unable to reach Microsoft OAuth server.", error_code="network_error") from exc

        if response.status_code != 200:
            raise _parse_oauth_error(response, "Failed to exchange Microsoft authorization code.")

        data = response.json()
        access_token = data.get("access_token")
        if not access_token:
            raise OAuthProviderError("Microsoft OAuth response missing access token.", error_code="missing_token")

        scope_str = str(data.get("scope") or " ".join(OUTLOOK_SCOPES))
        return OAuthTokenBundle(
            access_token=access_token,
            refresh_token=data.get("refresh_token"),
            expires_in=int(data["expires_in"]) if data.get("expires_in") is not None else None,
            scopes=scope_str.split(),
        )

    def fetch_identity(self, access_token: str) -> OAuthAccountIdentity:
        try:
            with httpx.Client(timeout=10.0) as client:
                response = client.get(
                    self.GRAPH_ME_ENDPOINT,
                    headers={"Authorization": f"Bearer {access_token}"},
                )
        except httpx.HTTPError as exc:
            raise OAuthProviderError("Unable to reach Microsoft Graph API.", error_code="network_error") from exc

        if response.status_code != 200:
            raise _parse_oauth_error(response, "Failed to verify Microsoft Graph identity.")

        data = response.json()
        raw_email = data.get("mail") or data.get("userPrincipalName") or ""
        email = str(raw_email).strip().lower()
        if not email or "@" not in email:
            raise OAuthProviderError("Microsoft account email was not returned.", error_code="missing_email")
        display_name = str(data.get("displayName") or email).strip()
        return OAuthAccountIdentity(email_address=email, display_name=display_name)

    def refresh_access_token(self, refresh_token: str) -> OAuthTokenBundle:
        client_id, client_secret, tenant_id, _ = self._require_configured()
        try:
            with httpx.Client(timeout=10.0) as client:
                response = client.post(
                    self._token_endpoint(tenant_id),
                    data={
                        "client_id": client_id,
                        "client_secret": client_secret,
                        "refresh_token": refresh_token,
                        "grant_type": "refresh_token",
                        "scope": " ".join(OUTLOOK_SCOPES),
                    },
                )
        except httpx.HTTPError as exc:
            raise OAuthProviderError("Unable to reach Microsoft token endpoint.", error_code="network_error") from exc

        if response.status_code != 200:
            raise _parse_oauth_error(response, "Failed to refresh Microsoft access token.")

        data = response.json()
        access_token = data.get("access_token")
        if not access_token:
            raise OAuthProviderError("Microsoft refresh response missing access token.", error_code="missing_token")

        return OAuthTokenBundle(
            access_token=access_token,
            refresh_token=data.get("refresh_token"),
            expires_in=int(data["expires_in"]) if data.get("expires_in") is not None else None,
            scopes=str(data.get("scope") or "").split(),
        )

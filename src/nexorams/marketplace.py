"""Marketplace app authorization for apps hosted outside Nexora.

An installed app's SERVER trades the one-time code Nexora sends to its launch address for short-lived tokens, keeps them fresh, asks Nexora whether a token is
still good, and revokes tokens when a user disconnects. Nothing here may run in a browser: the client secret must stay on your server.

    auth = MarketplaceAuth(client_id=os.environ["NEXORA_CLIENT_ID"], client_secret=os.environ["NEXORA_CLIENT_SECRET"])
    tokens = auth.exchange_code(code=request.args["code"], redirect_uri="https://app.example.com/nexora/launch")
    nexora = Nexora(api_key=tokens.access_token)   # the SDK accepts an installation access token (nxi_...) like an API key
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import httpx

from .exceptions import (
    AuthenticationError,
    ConflictError,
    NexoraError,
    NotFoundError,
    PermissionDeniedError,
    RateLimitError,
    ValidationError,
)

DEFAULT_BASE_URL = "https://api.nexoragms.com/api/v1"


@dataclass(frozen=True)
class TokenSet:
    """Tokens from the token endpoint. ``claims`` carries the verified claims (``userId`` is present when a user opened the app)."""

    access_token: str
    refresh_token: str
    expires_in: int
    expires_at: float
    refresh_token_expires_in: Optional[int] = None
    scope: List[str] = field(default_factory=list)
    installation_id: Optional[str] = None
    claims: Optional[Dict[str, Any]] = None

    def is_expiring(self, within_seconds: int = 60) -> bool:
        return time.time() >= self.expires_at - within_seconds


class MarketplaceAuth:
    """Server-side client for ``/marketplace/oauth`` (token, introspect, revoke)."""

    def __init__(
        self,
        client_id: str,
        client_secret: str,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 15.0,
        http_client: Optional[httpx.Client] = None,
    ) -> None:
        if not client_id or not client_secret:
            raise NexoraError("client_id and client_secret are required.", code="MISSING_CLIENT_CREDENTIALS", status_code=400)
        self._client_id = client_id.strip()
        self._client_secret = client_secret.strip()
        self._base_url = base_url.rstrip("/")
        self._http = http_client or httpx.Client(timeout=timeout)

    def __repr__(self) -> str:  # never print the secret
        return f"MarketplaceAuth(client_id={self._client_id!r})"

    # ── public API ──────────────────────────────────────────────────────────────
    def exchange_code(self, code: str, redirect_uri: str, code_verifier: Optional[str] = None) -> TokenSet:
        """Trade the one-time ``code`` (valid 60 seconds, single use) for tokens. ``redirect_uri`` is the address the code was sent to."""
        if not code or not redirect_uri:
            raise NexoraError("code and redirect_uri are required.", code="INVALID_REQUEST", status_code=400)
        body: Dict[str, Any] = {"grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri}
        if code_verifier:
            body["code_verifier"] = code_verifier
        return self._token_set(self._post("/marketplace/oauth/token", body))

    def refresh(self, refresh_token: str) -> TokenSet:
        """Refresh tokens work ONCE: the response holds the next one, which you must store before using the new access token."""
        if not refresh_token:
            raise NexoraError("refresh_token is required.", code="INVALID_REQUEST", status_code=400)
        return self._token_set(self._post("/marketplace/oauth/token", {"grant_type": "refresh_token", "refresh_token": refresh_token}))

    def introspect(self, token: str) -> Dict[str, Any]:
        """Is this access token still good, and what does it say? Always returns; ``{"active": False}`` for anything not live and issued to your client."""
        if not token:
            raise NexoraError("token is required.", code="INVALID_REQUEST", status_code=400)
        out = self._post("/marketplace/oauth/introspect", {"token": token})
        return out if isinstance(out, dict) and out.get("active") is True else {"active": False}

    def webhook_secret(self, token: str) -> Dict[str, Any]:
        """The signing secret for the installation behind an access token from the connection the ORGANIZATION ADMINISTRATOR made (not one issued for a person
        who launched the app). Call it on your server and keep the secret out of logs and the browser. During a rotation grace window ``previousSecret`` is also
        returned; ``verify_signature`` accepts a delivery signed with either (pass the one you hold)."""
        if not token:
            raise NexoraError("token is required.", code="INVALID_REQUEST", status_code=400)
        return self._post("/marketplace/oauth/webhook-secret", {"token": token})

    def revoke(self, token: str) -> None:
        """End a token: a refresh token ends the whole connection, an access token only itself. Always succeeds for an authenticated client."""
        if not token:
            raise NexoraError("token is required.", code="INVALID_REQUEST", status_code=400)
        self._post("/marketplace/oauth/revoke", {"token": token})

    # ── internals ───────────────────────────────────────────────────────────────
    def _post(self, path: str, params: Dict[str, Any]) -> Dict[str, Any]:
        body = {**params, "client_id": self._client_id, "client_secret": self._client_secret}
        try:
            response = self._http.post(f"{self._base_url}{path}", json=body, headers={"Accept": "application/json", "User-Agent": "Nexora-Python-SDK-Marketplace"})
        except httpx.TimeoutException as exc:
            raise NexoraError("The token request timed out.", code="REQUEST_TIMEOUT", status_code=408) from exc
        except httpx.HTTPError as exc:
            raise NexoraError("Network connection failed.", code="NETWORK_ERROR", status_code=0) from exc
        try:
            data = response.json()
        except ValueError:
            data = None
        if response.is_success:
            return data if isinstance(data, dict) else {}
        err = (data or {}).get("error", {}) if isinstance(data, dict) else {}
        status = response.status_code
        kwargs = dict(
            message=err.get("message") or f"Token request failed with status {status}",
            code=err.get("code") or f"HTTP_{status}",
            status_code=status,
            request_id=err.get("requestId") or response.headers.get("x-request-id"),
        )
        cls = {400: ValidationError, 401: AuthenticationError, 403: PermissionDeniedError, 404: NotFoundError, 409: ConflictError, 429: RateLimitError}.get(status, NexoraError)
        exc = cls(**kwargs)
        alias = err.get("alias")
        exc.alias = alias if isinstance(alias, str) else None
        raise exc

    @staticmethod
    def _token_set(data: Dict[str, Any]) -> TokenSet:
        expires_in = int(data.get("expires_in") or 0)
        scope = data.get("scope")
        return TokenSet(
            access_token=data["access_token"], refresh_token=data["refresh_token"], expires_in=expires_in, expires_at=time.time() + expires_in,
            refresh_token_expires_in=data.get("refresh_token_expires_in"), scope=scope.split(" ") if isinstance(scope, str) and scope else [],
            installation_id=data.get("installation_id"), claims=data.get("claims") if isinstance(data.get("claims"), dict) else None,
        )

"""MarketplaceAuth: code exchange, refresh, introspection and revocation against a stand-in token endpoint."""

from __future__ import annotations

import json
import time
from typing import Any, Callable, Dict, List

import httpx
import pytest

from nexorams import MarketplaceAuth, NexoraError, PermissionDeniedError, RateLimitError, TokenSet, ValidationError, AuthenticationError

CLIENT_ID = "nxc_" + "a" * 24
CLIENT_SECRET = "nxs_" + "b" * 64
CLAIMS = {"iss": "nexora-marketplace", "aud": CLIENT_ID, "sub": "u1", "userId": "u1", "organizationId": "o1", "installationId": "i1", "appId": "a1", "environment": "LIVE", "scope": ["school.students.read"], "iat": 1, "exp": 901, "jti": "j1"}
TOKEN_BODY = {"access_token": "nxi_" + "1" * 64, "token_type": "Bearer", "expires_in": 900, "refresh_token": "nxr_" + "2" * 64, "refresh_token_expires_in": 100, "scope": "school.students.read school.attendance.read", "installation_id": "i1", "claims": CLAIMS}


def make(handler: Callable[[httpx.Request], httpx.Response]) -> tuple[MarketplaceAuth, List[httpx.Request]]:
    seen: List[httpx.Request] = []

    def wrapped(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    return MarketplaceAuth(CLIENT_ID, CLIENT_SECRET, base_url="https://api.test/api/v1", http_client=httpx.Client(transport=httpx.MockTransport(wrapped))), seen


def body(request: httpx.Request) -> Dict[str, Any]:
    return json.loads(request.content)


def test_exchange_code_sends_the_documented_request_and_returns_a_typed_token_set() -> None:
    auth, seen = make(lambda r: httpx.Response(200, json=TOKEN_BODY))
    tokens = auth.exchange_code(code="nxa_" + "c" * 43, redirect_uri="https://app.example.com/nexora/launch")
    assert isinstance(tokens, TokenSet)
    assert tokens.access_token == TOKEN_BODY["access_token"] and tokens.refresh_token == TOKEN_BODY["refresh_token"]
    assert tokens.scope == ["school.students.read", "school.attendance.read"] and tokens.installation_id == "i1" and tokens.claims["userId"] == "u1"
    assert abs(tokens.expires_at - (time.time() + 900)) < 5 and not tokens.is_expiring() and tokens.is_expiring(within_seconds=901)
    req = seen[0]
    assert req.method == "POST" and req.url.path == "/api/v1/marketplace/oauth/token" and not req.url.query, "credentials are never in the URL"
    assert body(req) == {"grant_type": "authorization_code", "code": "nxa_" + "c" * 43, "redirect_uri": "https://app.example.com/nexora/launch", "client_id": CLIENT_ID, "client_secret": CLIENT_SECRET}


def test_code_verifier_is_sent_only_when_given_and_refresh_uses_the_refresh_grant() -> None:
    auth, seen = make(lambda r: httpx.Response(200, json=TOKEN_BODY))
    auth.exchange_code("nxa_x", "https://app.example.com/l", code_verifier="v" * 50)
    assert body(seen[0])["code_verifier"] == "v" * 50
    auth.refresh("nxr_" + "3" * 64)
    assert body(seen[1])["grant_type"] == "refresh_token" and body(seen[1])["refresh_token"] == "nxr_" + "3" * 64 and "code" not in body(seen[1])


def test_a_token_set_without_claims_still_works() -> None:
    without = {k: v for k, v in TOKEN_BODY.items() if k != "claims"}
    auth, _ = make(lambda r: httpx.Response(200, json=without))
    assert auth.refresh("nxr_x").claims is None


def test_errors_keep_code_alias_status_and_request_id() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"error": {"code": "INVALID_GRANT", "alias": "AUTHORIZATION_CODE_EXPIRED", "message": "bad code", "requestId": "req_1"}})

    auth, _ = make(handler)
    with pytest.raises(ValidationError) as info:
        auth.exchange_code("nxa_x", "https://app.example.com/l")
    e = info.value
    assert e.code == "INVALID_GRANT" and e.alias == "AUTHORIZATION_CODE_EXPIRED" and e.status_code == 400 and e.request_id == "req_1" and e.is_code("AUTHORIZATION_CODE_EXPIRED")


@pytest.mark.parametrize("status,cls", [(401, AuthenticationError), (403, PermissionDeniedError), (429, RateLimitError), (500, NexoraError)])
def test_status_maps_to_the_sdk_error_types(status: int, cls: type) -> None:
    auth, _ = make(lambda r: httpx.Response(status, json={"error": {"code": "X", "message": "m"}}))
    with pytest.raises(cls):
        auth.refresh("nxr_x")


def test_introspect_returns_claims_when_active_and_inactive_otherwise() -> None:
    answers = iter([{"active": True, **CLAIMS}, {"active": False}, {"unexpected": True}])
    auth, seen = make(lambda r: httpx.Response(200, json=next(answers)))
    live = auth.introspect("nxi_" + "1" * 64)
    assert live["active"] is True and live["organizationId"] == "o1" and seen[0].url.path.endswith("/marketplace/oauth/introspect")
    assert auth.introspect("nxi_x") == {"active": False}
    assert auth.introspect("nxi_x") == {"active": False}, "anything that is not an explicit active:true is inactive"


def test_webhook_secret_posts_the_token_and_returns_the_secret() -> None:
    auth, seen = make(lambda r: httpx.Response(200, json={"secret": "whsec_new", "version": 3, "previousSecret": "whsec_old"}))
    out = auth.webhook_secret("nxi_" + "1" * 64)
    assert out["secret"] == "whsec_new" and out["previousSecret"] == "whsec_old" and seen[0].url.path.endswith("/marketplace/oauth/webhook-secret")
    assert body(seen[0])["token"] == "nxi_" + "1" * 64 and body(seen[0])["client_id"]
    with pytest.raises(NexoraError):
        auth.webhook_secret("")


def test_verify_signature_accepts_either_signature_in_a_grace_window_header() -> None:
    import hashlib
    import hmac as _hmac
    import time

    from nexorams.resources.webhooks import WebhooksResource as W

    payload = '{"id":"evt_1","data":{"installationId":"i1"}}'
    ts = int(time.time())

    def sig(secret: str, t: int = ts) -> str:
        return _hmac.new(secret.encode(), f"{t}.{payload}".encode(), hashlib.sha256).hexdigest()

    header = f"t={ts},v1={sig('whsec_old')},v1={sig('whsec_new')}"
    assert W.verify_signature(payload, header, "whsec_old") and W.verify_signature(payload, header, "whsec_new")
    assert not W.verify_signature(payload, header, "whsec_other")
    assert W.verify_signature(payload, f"t={ts},v1=zz,v1={'0' * 64},v1={sig('whsec_new')}", "whsec_new")
    assert W.verify_signature(payload, f"t={ts},v1={sig('whsec_new')}", "whsec_new")
    assert not W.verify_signature(payload + " ", header, "whsec_new")
    assert not W.verify_signature(payload, f"t={ts - 4000},v1={sig('whsec_new', ts - 4000)},v1={'0' * 64}", "whsec_new"), "older than the tolerance"
    assert not W.verify_signature(payload, f"t={ts},v1=zz,v1=", "whsec_new")


def test_revoke_posts_the_token_and_returns_nothing() -> None:
    auth, seen = make(lambda r: httpx.Response(200, json={}))
    assert auth.revoke("nxr_" + "4" * 64) is None
    assert seen[0].url.path.endswith("/marketplace/oauth/revoke") and body(seen[0])["token"] == "nxr_" + "4" * 64


def test_required_arguments_are_checked_before_anything_is_sent() -> None:
    auth, seen = make(lambda r: httpx.Response(200, json=TOKEN_BODY))
    for call in (lambda: auth.exchange_code("", "https://x"), lambda: auth.exchange_code("nxa_x", ""), lambda: auth.refresh(""), lambda: auth.introspect(""), lambda: auth.revoke("")):
        with pytest.raises(NexoraError) as info:
            call()
        assert info.value.code == "INVALID_REQUEST"
    with pytest.raises(NexoraError) as info:
        MarketplaceAuth("", "")
    assert info.value.code == "MISSING_CLIENT_CREDENTIALS"
    assert seen == []


def test_the_secret_never_appears_in_repr_or_in_an_error() -> None:
    auth, _ = make(lambda r: httpx.Response(401, json={"error": {"code": "INVALID_CLIENT", "message": "Client authentication failed."}}))
    assert CLIENT_SECRET not in repr(auth) and CLIENT_SECRET not in str(auth)
    with pytest.raises(AuthenticationError) as info:
        auth.refresh("nxr_x")
    assert CLIENT_SECRET not in str(info.value) and CLIENT_SECRET not in repr(info.value)


def test_network_failures_become_sdk_errors() -> None:
    def boom(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    def slow(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow")

    for handler, code in ((boom, "NETWORK_ERROR"), (slow, "REQUEST_TIMEOUT")):
        auth, _ = make(handler)
        with pytest.raises(NexoraError) as info:
            auth.refresh("nxr_x")
        assert info.value.code == code

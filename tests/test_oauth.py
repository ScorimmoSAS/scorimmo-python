import base64
import hashlib
import json
import re
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
import respx

from scorimmo import ScorimmoOAuth
from scorimmo.client import ScorimmoApiError, ScorimmoAuthError, ScorimmoClient

BASE_URL = "https://pro.scorimmo.com"
OAUTH_TOKENS = {"access_token": "jwt-oauth", "token_type": "Bearer", "expires_in": 3600, "refresh_token": "rotated", "scope": "api_v2"}


def body_of(route: respx.Route) -> dict:
    return json.loads(route.calls.last.request.content)


# ── PKCE ──────────────────────────────────────────────────────────────────────

def test_generate_pkce_produces_s256_challenge():
    pkce = ScorimmoOAuth.generate_pkce()
    assert 43 <= len(pkce["code_verifier"]) <= 128
    assert re.fullmatch(r"[A-Za-z0-9_-]+", pkce["code_verifier"])
    digest = hashlib.sha256(pkce["code_verifier"].encode()).digest()
    assert pkce["code_challenge"] == base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def test_generated_values_are_unique():
    assert ScorimmoOAuth.generate_pkce() != ScorimmoOAuth.generate_pkce()
    assert ScorimmoOAuth.generate_state() != ScorimmoOAuth.generate_state()


# ── Endpoints ─────────────────────────────────────────────────────────────────

@respx.mock
def test_register_posts_redirect_uris_and_name():
    route = respx.post(f"{BASE_URL}/api/v2/oauth/register").mock(return_value=httpx.Response(201, json={"client_id": "abc"}))
    assert ScorimmoOAuth().register(["https://app.test/cb"], "Outil")["client_id"] == "abc"
    assert body_of(route) == {"redirect_uris": ["https://app.test/cb"], "client_name": "Outil"}


def test_register_rejects_empty_redirect_uris():
    with pytest.raises(ValueError, match="at least one redirect URI"):
        ScorimmoOAuth().register([])


def test_authorization_url_encodes_parameters():
    url = urlsplit(ScorimmoOAuth("https://crm.test/").authorization_url("abc", "https://app.test/cb?x=1", "challenge", "etat"))
    assert f"{url.scheme}://{url.netloc}{url.path}" == "https://crm.test/api/v2/oauth/authorize"
    assert parse_qs(url.query) == {
        "client_id": ["abc"],
        "redirect_uri": ["https://app.test/cb?x=1"],
        "state": ["etat"],
        "code_challenge": ["challenge"],
        "code_challenge_method": ["S256"],
    }


@respx.mock
def test_exchange_code_posts_authorization_code_grant():
    route = respx.post(f"{BASE_URL}/api/v2/oauth/token").mock(return_value=httpx.Response(200, json=OAUTH_TOKENS))
    tokens = ScorimmoOAuth().exchange_code("code-1", "verifier", "https://app.test/cb", "abc")
    assert tokens["refresh_token"] == "rotated"
    assert body_of(route) == {
        "grant_type": "authorization_code",
        "code": "code-1",
        "code_verifier": "verifier",
        "redirect_uri": "https://app.test/cb",
        "client_id": "abc",
    }


@respx.mock
def test_exchange_code_exposes_oauth_error():
    body = {"error": "invalid_grant", "error_description": "PKCE verification failed"}
    respx.post(f"{BASE_URL}/api/v2/oauth/token").mock(return_value=httpx.Response(400, json=body))
    with pytest.raises(ScorimmoApiError, match="PKCE verification failed") as exc:
        ScorimmoOAuth().exchange_code("c", "v", "r", "abc")
    assert exc.value.api_code == "invalid_grant"
    assert exc.value.status_code == 400
    assert exc.value.body == body


@respx.mock
def test_network_error_has_status_zero():
    respx.post(f"{BASE_URL}/api/v2/oauth/revoke").mock(side_effect=httpx.ConnectError("timeout"))
    with pytest.raises(ScorimmoApiError) as exc:
        ScorimmoOAuth().revoke("token")
    assert exc.value.status_code == 0


@respx.mock
def test_revoke_accepts_null_body():
    route = respx.post(f"{BASE_URL}/api/v2/oauth/revoke").mock(return_value=httpx.Response(200, content=b"null"))
    ScorimmoOAuth().revoke("refresh")
    assert body_of(route) == {"token": "refresh"}


# ── ScorimmoClient en mode OAuth ──────────────────────────────────────────────

def oauth_client() -> ScorimmoClient:
    return ScorimmoClient(base_url=BASE_URL, refresh_token="initial", oauth_client_id="abc")


@respx.mock
def test_client_renews_through_oauth_endpoint():
    route = respx.post(f"{BASE_URL}/api/v2/oauth/token").mock(return_value=httpx.Response(200, json=OAUTH_TOKENS))
    client = oauth_client()
    assert client.get_token() == "jwt-oauth"
    assert client.get_refresh_token() == "rotated"
    assert body_of(route) == {"grant_type": "refresh_token", "refresh_token": "initial", "client_id": "abc"}


@respx.mock
def test_client_without_oauth_keeps_auth_refresh():
    route = respx.post(f"{BASE_URL}/api/v2/auth/refresh").mock(return_value=httpx.Response(200, json=OAUTH_TOKENS))
    ScorimmoClient(base_url=BASE_URL, refresh_token="initial").get_token()
    assert route.called


@respx.mock
def test_client_converts_invalid_grant_to_auth_error():
    respx.post(f"{BASE_URL}/api/v2/oauth/token").mock(
        return_value=httpx.Response(400, json={"error": "invalid_grant", "error_description": "Refresh token already used"})
    )
    with pytest.raises(ScorimmoAuthError, match="already used"):
        oauth_client().get_token()


@respx.mock
def test_client_keeps_access_denied_as_api_error():
    respx.post(f"{BASE_URL}/api/v2/oauth/token").mock(
        return_value=httpx.Response(403, json={"error": "access_denied", "error_description": "Account has no API access"})
    )
    with pytest.raises(ScorimmoApiError) as exc:
        oauth_client().get_token()
    assert exc.value.api_code == "access_denied"


def test_oauth_client_id_requires_refresh_token():
    with pytest.raises(ValueError, match="refresh_token"):
        ScorimmoClient(email="a", password="b", oauth_client_id="abc")

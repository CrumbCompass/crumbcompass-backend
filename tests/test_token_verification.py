"""
Login tokens are checked locally against the provider's public keys (JWKS),
not with a call to Supabase per request. Keys and tokens are made here;
nothing leaves the process.
"""
import time

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import HTTPException

import app.core.supabase_auth as supabase_auth
from app.core.security import auth_client

URL = "https://example.supabase.co"
ISSUER = f"{URL}/auth/v1"
JWKS_PATH = "/auth/v1/.well-known/jwks.json"
USER_ID = "8f0c6a1e-2b7d-4c55-9e3a-1d2f3a4b5c6d"


def _key(kid):
    private = ec.generate_private_key(ec.SECP256R1())
    public = jwt.algorithms.ECAlgorithm.to_jwk(private.public_key(), as_dict=True)
    return private, {**public, "kid": kid, "alg": "ES256", "use": "sig"}


KEY_A = _key("key-a")
KEY_B = _key("key-b")


def _token(key=KEY_A, kid=None, alg="ES256", **overrides):
    now = int(time.time())
    claims = {
        "sub": USER_ID, "email": "maja.l@example.dk", "user_metadata": {"username": "maja"},
        "aud": "authenticated", "iss": ISSUER, "iat": now, "exp": now + 3600, "role": "authenticated",
    }
    claims.update(overrides)
    claims = {k: v for k, v in claims.items() if v is not None}
    return jwt.encode(claims, key[0], algorithm=alg, headers={"kid": kid or key[1]["kid"]})


class FakeSupabase:
    """Serves the JWKS and GET /auth/v1/user, and counts the calls."""

    def __init__(self):
        self.keys = [KEY_A[1]]
        self.jwks_status = 200
        self.jwks_calls = 0
        self.user_calls = 0

    def handler(self, request):
        if request.url.path == JWKS_PATH:
            self.jwks_calls += 1
            return httpx.Response(self.jwks_status, json={"keys": self.keys})
        if request.url.path == "/auth/v1/user":
            self.user_calls += 1
            if request.headers.get("authorization") == "Bearer good-legacy-token":
                return httpx.Response(200, json={"id": "legacy-uuid", "email": "old@example.dk"})
            return httpx.Response(401, json={"msg": "invalid JWT"})
        return httpx.Response(404)


@pytest.fixture
def supabase(monkeypatch):
    fake = FakeSupabase()
    real = httpx.AsyncClient
    monkeypatch.setattr(
        supabase_auth.httpx, "AsyncClient",
        lambda **kw: real(transport=httpx.MockTransport(fake.handler), **kw),
    )
    monkeypatch.setattr(auth_client, "supabase_url", URL)
    monkeypatch.setattr(auth_client, "supabase_key", "sb_publishable_test")
    monkeypatch.setattr(auth_client, "_jwks", {})
    monkeypatch.setattr(auth_client, "_jwks_fetched_at", float("-inf"))
    return fake


async def _rejected(token):
    with pytest.raises(HTTPException) as e:
        await auth_client.verify_token(token)
    assert e.value.status_code == 401


@pytest.mark.anyio
async def test_valid_token_is_checked_locally(supabase):
    user = await auth_client.verify_token(_token())
    assert user == {"id": USER_ID, "email": "maja.l@example.dk", "user_metadata": {"username": "maja"}}
    assert supabase.user_calls == 0


@pytest.mark.anyio
async def test_keys_are_cached_between_requests(supabase):
    for _ in range(3):
        await auth_client.verify_token(_token())
    assert supabase.jwks_calls == 1
    assert supabase.user_calls == 0


@pytest.mark.anyio
@pytest.mark.parametrize("claims", [
    {"exp": int(time.time()) - 60},           # expired
    {"iss": "https://evil.example/auth/v1"},  # another project or provider
    {"aud": "anon"},                          # not a user session
    {"sub": None},                            # no user id
])
async def test_bad_claims_are_401(supabase, claims):
    await _rejected(_token(**claims))


@pytest.mark.anyio
async def test_token_signed_by_another_key_is_401(supabase):
    await _rejected(_token(key=KEY_B, kid="key-a"))  # claims to be key-a, signed with key-b


@pytest.mark.anyio
async def test_garbage_token_is_401_without_calling_supabase(supabase):
    await _rejected("not-a-jwt")
    assert supabase.user_calls == 0


@pytest.mark.anyio
async def test_rotated_in_key_is_picked_up(supabase, monkeypatch):
    await auth_client.verify_token(_token())
    supabase.keys = [KEY_A[1], KEY_B[1]]
    monkeypatch.setattr(supabase_auth, "JWKS_MIN_REFETCH_SECONDS", 0)
    user = await auth_client.verify_token(_token(key=KEY_B))
    assert user["id"] == USER_ID
    assert supabase.jwks_calls == 2


@pytest.mark.anyio
async def test_legacy_hs256_token_falls_back_to_supabase(supabase):
    legacy = jwt.encode({"sub": "x"}, "a-shared-secret-of-thirty-two-bytes!", algorithm="HS256")
    await _rejected(legacy)  # Supabase says no
    assert supabase.user_calls == 1


@pytest.mark.anyio
async def test_unknown_key_falls_back_to_supabase(supabase):
    await _rejected(_token(key=KEY_B))  # key-b isn't published
    assert supabase.user_calls == 1


@pytest.mark.anyio
async def test_keys_unreachable_falls_back_to_supabase(supabase, monkeypatch):
    supabase.jwks_status = 503
    monkeypatch.setattr(auth_client, "_call", _legacy_ok)
    user = await auth_client.verify_token(_token())
    assert user["id"] == "legacy-uuid"


async def _legacy_ok(method, path, **kwargs):
    assert (method, path) == ("GET", "/user")
    return httpx.Response(200, json={"id": "legacy-uuid", "email": "old@example.dk"})

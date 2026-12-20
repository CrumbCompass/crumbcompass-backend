"""Rate limiting (app/core/rate_limit.py): limits, client IP, Supabase IP forwarding."""
import httpx
import pytest

from app.core.config import parse_rate_limit, settings
from app.core.rate_limit import RateLimiter, current_client_ip
from app.core.security import auth_client

API = "/api/v1"


@pytest.fixture
def gotrue(monkeypatch):
    """Supabase Auth that accepts every call; counts sign-ins."""
    calls = []

    async def fake_request(method, path, *, token=None, json=None, params=None):
        calls.append(path)
        if path == "/token":
            return httpx.Response(200, json={
                "access_token": "a", "refresh_token": "r",
                "user": {"id": "uuid", "email": json["email"] if json and "email" in json else "x@y.dk",
                         "user_metadata": {}},
            })
        return httpx.Response(200, json={})

    monkeypatch.setattr(auth_client, "supabase_url", "https://example.supabase.co")
    monkeypatch.setattr(auth_client, "supabase_key", "sb_publishable_test")
    monkeypatch.setattr(auth_client, "_auth_request", fake_request)
    return calls


def _bakery_id(client):
    return client.get(f"{API}/bakeries").json()[0]["id"]


# ---------------------------------------------------------------- parsing

def test_parse_rate_limit():
    assert parse_rate_limit("5/minute;20/hour") == ((5, 60), (20, 3600))
    assert parse_rate_limit("1/second; 2/days") == ((1, 1), (2, 86400))
    assert parse_rate_limit("") == ()


@pytest.mark.parametrize("bad", ["5", "x/minute", "0/minute", "5/fortnight", "-1/hour"])
def test_bad_rate_limit_is_refused(bad):
    with pytest.raises(ValueError):
        parse_rate_limit(bad)


def test_bad_rate_limit_setting_fails_at_startup(monkeypatch):
    from app.core.config import Settings

    monkeypatch.setenv("RATE_LIMIT_DEFAULT", "lots")
    with pytest.raises(ValueError):
        Settings()


# ---------------------------------------------------------------- the counter

def test_limiter_blocks_after_limit_and_reports_wait():
    limiter = RateLimiter()
    rules = ((2, 60),)
    assert limiter.hit("k", rules) is None
    assert limiter.hit("k", rules) is None
    wait = limiter.hit("k", rules)
    assert wait is not None and 1 <= wait <= 60
    assert limiter.hit("other", rules) is None  # keys are separate


def test_limiter_window_resets(monkeypatch):
    import app.core.rate_limit as rl

    now = [1000.0]
    monkeypatch.setattr(rl.time, "monotonic", lambda: now[0])
    limiter = RateLimiter()
    rules = ((1, 60),)
    assert limiter.hit("k", rules) is None
    assert limiter.hit("k", rules) is not None
    now[0] += 61
    assert limiter.hit("k", rules) is None


def test_limiter_forgets_expired_windows(monkeypatch):
    import app.core.rate_limit as rl

    now = [1000.0]
    monkeypatch.setattr(rl.time, "monotonic", lambda: now[0])
    limiter = RateLimiter()
    for i in range(50):
        limiter.hit(f"k{i}", ((5, 60),))
    now[0] += 120
    limiter.hit("fresh", ((5, 60),))
    assert len(limiter._windows) == 1


# ---------------------------------------------------------------- routes

def test_login_is_limited_per_ip(client, gotrue, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_LOGIN_IP", "2/minute")
    for i in range(2):
        r = client.post(f"{API}/auth/login", json={"email": f"u{i}@example.dk", "password": "pw-123456"})
        assert r.status_code == 200, r.text
    r = client.post(f"{API}/auth/login", json={"email": "u9@example.dk", "password": "pw-123456"})
    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) >= 1
    assert "try again" in r.json()["detail"]


def test_login_is_limited_per_email_across_ips(client, gotrue, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_LOGIN_EMAIL", "2/minute")
    for i in range(2):
        r = client.post(
            f"{API}/auth/login",
            json={"email": "Maja.L@example.dk", "password": "pw-123456"},
            headers={"CF-Connecting-IP": f"203.0.113.{i}"},
        )
        assert r.status_code == 200, r.text
    r = client.post(
        f"{API}/auth/login",
        json={"email": "maja.l@example.dk", "password": "pw-123456"},
        headers={"CF-Connecting-IP": "203.0.113.50"},
    )
    assert r.status_code == 429


def test_refused_login_never_reaches_supabase(client, gotrue, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_LOGIN_IP", "1/minute")
    client.post(f"{API}/auth/login", json={"email": "a@example.dk", "password": "pw-123456"})
    client.post(f"{API}/auth/login", json={"email": "b@example.dk", "password": "pw-123456"})
    assert gotrue.count("/token") == 1


def test_forgot_password_is_limited_per_email(client, gotrue):
    # Default 3/hour per email; vary the IP so only the email limit applies.
    codes = [
        client.post(
            f"{API}/auth/forgot-password",
            json={"email": "maja.l@example.dk"},
            headers={"CF-Connecting-IP": f"198.51.100.{i}"},
        ).status_code
        for i in range(4)
    ]
    assert codes == [200, 200, 200, 429]


def test_forgot_password_is_limited_per_ip(client, gotrue):
    codes = [
        client.post(f"{API}/auth/forgot-password", json={"email": f"u{i}@example.dk"}).status_code
        for i in range(4)
    ]
    assert codes == [200, 200, 200, 429]


def test_register_is_limited_per_ip(client, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_REGISTER_IP", "1/hour")
    body = {"username": "newbie", "email": "newbie@example.dk", "password": "Pw-1234567"}
    first = client.post(f"{API}/auth/register", json=body)
    assert first.status_code != 429  # 503 here: Supabase is off in tests
    assert client.post(f"{API}/auth/register", json=body).status_code == 429


def test_reviews_are_limited_per_user(client, as_user, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_REVIEW_CREATE", "2/hour")
    bakery = _bakery_id(client)
    body = {"review": "Good bread", "overallRating": 8, "bakeryId": bakery}
    assert client.post(f"{API}/reviews/bakery", json=body).status_code == 201
    assert client.post(f"{API}/reviews/bakery", json=body).status_code == 201
    r = client.post(f"{API}/reviews/bakery", json=body, headers={"CF-Connecting-IP": "203.0.113.7"})
    assert r.status_code == 429  # a new IP doesn't help a logged-in user


def test_anonymous_reviews_are_limited_per_ip(client, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_REVIEW_CREATE", "1/hour")
    body = {"review": "Nice", "overallRating": 7, "bakeryId": _bakery_id(client)}
    assert client.post(f"{API}/reviews/bakery", json=body).status_code == 201
    assert client.post(f"{API}/reviews/bakery", json=body).status_code == 429
    other_ip = client.post(f"{API}/reviews/bakery", json=body, headers={"CF-Connecting-IP": "203.0.113.8"})
    assert other_ip.status_code == 201


def test_default_limit_covers_every_api_route(client, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_DEFAULT", "3/minute")
    codes = [client.get(f"{API}/bakeries").status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]
    assert client.get("/health").status_code == 200  # outside /api: never limited


def test_429_from_the_default_limit_carries_cors_headers(client, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_DEFAULT", "1/minute")
    headers = {"Origin": "http://localhost:5173"}
    client.get(f"{API}/bakeries", headers=headers)
    r = client.get(f"{API}/bakeries", headers=headers)
    assert r.status_code == 429
    assert r.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_rate_limits_can_be_switched_off(client, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", False)
    monkeypatch.setattr(settings, "RATE_LIMIT_DEFAULT", "1/minute")
    assert [client.get(f"{API}/bakeries").status_code for _ in range(3)] == [200, 200, 200]


# ---------------------------------------------------------------- client IP

def test_x_forwarded_for_cannot_dodge_the_limit(client, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_DEFAULT", "2/minute")
    codes = [
        client.get(f"{API}/bakeries", headers={"X-Forwarded-For": f"10.0.0.{i}"}).status_code
        for i in range(3)
    ]
    assert codes[-1] == 429


def test_x_real_ip_is_trusted_only_with_the_origin_secret(client, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_DEFAULT", "1/minute")
    monkeypatch.setattr(settings, "ORIGIN_SECRET", "s3cret")
    # Wrong secret: X-Real-IP ignored, both count against the same address.
    forged = {"X-Origin-Secret": "guess", "X-Real-IP": "203.0.113.1"}
    assert client.get(f"{API}/bakeries", headers=forged).status_code == 200
    forged["X-Real-IP"] = "203.0.113.2"
    assert client.get(f"{API}/bakeries", headers=forged).status_code == 429
    # Right secret: each visitor gets its own limit.
    for ip in ("203.0.113.3", "203.0.113.4"):
        ok = {"X-Origin-Secret": "s3cret", "X-Real-IP": ip}
        assert client.get(f"{API}/bakeries", headers=ok).status_code == 200


def test_garbage_ip_header_falls_back_to_peer(client, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_DEFAULT", "1/minute")
    assert client.get(f"{API}/bakeries", headers={"CF-Connecting-IP": "not-an-ip"}).status_code == 200
    assert client.get(f"{API}/bakeries", headers={"CF-Connecting-IP": "also-not"}).status_code == 429


# ---------------------------------------------------------------- Supabase IP forwarding

@pytest.fixture
def wire(monkeypatch):
    """Capture the real HTTP requests _auth_request sends."""
    import app.core.supabase_auth as sec
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={})

    real = httpx.AsyncClient
    monkeypatch.setattr(sec.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    monkeypatch.setattr(auth_client, "supabase_url", "https://example.supabase.co")
    monkeypatch.setattr(auth_client, "supabase_key", "sb_publishable_abc")
    monkeypatch.setattr(settings, "SUPABASE_SECRET_KEY", "sb_secret_xyz")
    return seen


@pytest.mark.anyio
async def test_visitor_ip_is_forwarded_with_the_secret_key(wire):
    token = current_client_ip.set("203.0.113.9")
    try:
        await auth_client._auth_request("POST", "/recover", json={"email": "a@b.dk"})
    finally:
        current_client_ip.reset(token)
    req = wire[-1]
    assert req.headers["sb-forwarded-for"] == "203.0.113.9"
    assert req.headers["apikey"] == "sb_secret_xyz"  # Supabase ignores the header with a publishable key
    assert "authorization" not in req.headers


@pytest.mark.anyio
async def test_no_forwarding_without_a_visitor_or_when_off(wire, monkeypatch):
    await auth_client._auth_request("POST", "/recover", json={"email": "a@b.dk"})
    assert "sb-forwarded-for" not in wire[-1].headers
    assert wire[-1].headers["apikey"] == "sb_publishable_abc"

    monkeypatch.setattr(settings, "SUPABASE_FORWARD_CLIENT_IP", False)
    token = current_client_ip.set("203.0.113.9")
    try:
        await auth_client._auth_request("POST", "/recover", json={"email": "a@b.dk"})
    finally:
        current_client_ip.reset(token)
    assert "sb-forwarded-for" not in wire[-1].headers
    assert wire[-1].headers["apikey"] == "sb_publishable_abc"


@pytest.mark.anyio
async def test_no_forwarding_without_the_secret_key(wire, monkeypatch):
    monkeypatch.setattr(settings, "SUPABASE_SECRET_KEY", "")
    token = current_client_ip.set("203.0.113.9")
    try:
        await auth_client._auth_request("POST", "/recover", json={"email": "a@b.dk"})
    finally:
        current_client_ip.reset(token)
    assert "sb-forwarded-for" not in wire[-1].headers
    assert wire[-1].headers["apikey"] == "sb_publishable_abc"


def test_login_request_forwards_the_callers_ip(client, monkeypatch):
    """End to end: the middleware's client IP reaches the Supabase call."""
    seen = []

    async def fake_request(method, path, *, token=None, json=None, params=None):
        seen.append(current_client_ip.get())
        return httpx.Response(400, json={"error_description": "Invalid login credentials"})

    monkeypatch.setattr(auth_client, "supabase_url", "https://example.supabase.co")
    monkeypatch.setattr(auth_client, "supabase_key", "sb_publishable_test")
    monkeypatch.setattr(auth_client, "_auth_request", fake_request)
    client.post(
        f"{API}/auth/login",
        json={"email": "a@example.dk", "password": "pw-123456"},
        headers={"CF-Connecting-IP": "198.51.100.77"},
    )
    assert seen == ["198.51.100.77"]


@pytest.fixture
def refusing_wire(monkeypatch):
    """Supabase gateway that refuses the secret key (401 Invalid API key)."""
    import app.core.supabase_auth as sec
    seen = []

    def handler(request):
        seen.append(request)
        if request.headers["apikey"] == "sb_secret_bad":
            return httpx.Response(401, json={"message": "Invalid API key", "hint": "Double check your apikey"})
        return httpx.Response(400, json={"error_description": "Invalid login credentials"})

    real = httpx.AsyncClient
    monkeypatch.setattr(sec.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    monkeypatch.setattr(auth_client, "supabase_url", "https://example.supabase.co")
    monkeypatch.setattr(auth_client, "supabase_key", "sb_publishable_abc")
    monkeypatch.setattr(auth_client, "_secret_key_refused", False)
    monkeypatch.setattr(settings, "SUPABASE_SECRET_KEY", "sb_secret_bad")
    return seen


@pytest.mark.anyio
async def test_refused_secret_key_falls_back_to_publishable_key(refusing_wire):
    token = current_client_ip.set("203.0.113.9")
    try:
        r = await auth_client._auth_request("POST", "/token", params={"grant_type": "password"},
                                            json={"email": "a@b.dk", "password": "x"})
        # The user's own answer comes back, not the gateway's 401.
        assert r.status_code == 400
        assert [q.headers["apikey"] for q in refusing_wire] == ["sb_secret_bad", "sb_publishable_abc"]
        assert "sb-forwarded-for" not in refusing_wire[-1].headers

        # Later calls skip forwarding straight away.
        await auth_client._auth_request("POST", "/recover", json={"email": "a@b.dk"})
        assert refusing_wire[-1].headers["apikey"] == "sb_publishable_abc"
        assert len(refusing_wire) == 3
    finally:
        current_client_ip.reset(token)


@pytest.mark.anyio
async def test_user_401_is_not_mistaken_for_a_refused_key(monkeypatch):
    import app.core.supabase_auth as sec
    wire = []

    def handler(request):
        wire.append(request)
        return httpx.Response(401, json={"msg": "invalid JWT: token is expired"})

    real = httpx.AsyncClient
    monkeypatch.setattr(sec.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    monkeypatch.setattr(auth_client, "supabase_url", "https://example.supabase.co")
    monkeypatch.setattr(auth_client, "supabase_key", "sb_publishable_abc")
    monkeypatch.setattr(settings, "SUPABASE_SECRET_KEY", "sb_secret_xyz")
    monkeypatch.setattr(auth_client, "_secret_key_refused", False)
    token = current_client_ip.set("203.0.113.9")
    try:
        r = await auth_client._auth_request("GET", "/user", token="expired-jwt")
    finally:
        current_client_ip.reset(token)
    assert r.status_code == 401
    assert len(wire) == 1
    assert auth_client._secret_key_refused is False

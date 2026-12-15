"""
Rate limiting: fixed-window counters kept in this process's memory.

Why memory and not Redis: production runs one uvicorn worker on one instance
(render.yaml WEB_CONCURRENCY=1), so this process sees every request. With N
workers or instances each keeps its own counters and the real limit becomes N
times higher; move the counters to a shared store (Redis, REDIS_URL) before
scaling out. Counters reset when the process restarts.

Limits are set in app/core/config.py (RATE_LIMIT_*). Two layers:
- every /api request counts against RATE_LIMIT_DEFAULT per client IP
  (middleware in app/main.py);
- sensitive routes add their own, stricter rule with `enforce`, keyed by IP,
  email or user.
Over the limit the API answers 429 with a Retry-After header.

The client IP (`client_ip`) must be one a visitor can't choose, or a script
gets a fresh limit by sending a new X-Forwarded-For with every request.
"""
import hmac
import ipaddress
import math
import threading
import time
from contextvars import ContextVar
from typing import Dict, Optional, Tuple

from fastapi import HTTPException, Request, status

from app.core.config import parse_rate_limit, settings

# The current request's client IP, for code without the Request object
# (Supabase Auth calls forward it in Sb-Forwarded-For). Set by the middleware.
current_client_ip: ContextVar[Optional[str]] = ContextVar("current_client_ip", default=None)


def _valid_ip(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    value = value.strip()
    try:
        return str(ipaddress.ip_address(value))
    except ValueError:
        return None


def client_ip(request: Request) -> str:
    """
    The visitor's IP address, from sources a visitor can't forge:

    1. Through the web host's /api rewrite (Vercel): X-Real-IP, trusted only
       when X-Origin-Secret matches ORIGIN_SECRET. Vercel sets both and
       replaces any value the visitor sent.
    2. Straight to the backend: CLIENT_IP_HEADER (CF-Connecting-IP on Render,
       set by its Cloudflare edge to the connecting address).
    3. Otherwise the TCP peer (local runs, tests).

    X-Forwarded-For is never read here: anyone can send one.
    """
    secret = settings.ORIGIN_SECRET
    sent = request.headers.get("x-origin-secret")
    if secret and sent and hmac.compare_digest(sent.encode(), secret.encode()):
        ip = _valid_ip(request.headers.get("x-real-ip"))
        if ip:
            return ip
    if settings.CLIENT_IP_HEADER:
        ip = _valid_ip(request.headers.get(settings.CLIENT_IP_HEADER))
        if ip:
            return ip
    return request.client.host if request.client else "unknown"


class RateLimiter:
    """Fixed windows: a window opens at a key's first hit and lasts `seconds`."""

    SWEEP_EVERY_SECONDS = 60

    def __init__(self):
        # (key, seconds) -> (window start, hits)
        self._windows: Dict[Tuple[str, int], Tuple[float, int]] = {}
        self._lock = threading.Lock()
        self._last_sweep = time.monotonic()

    def hit(self, key: str, rules) -> Optional[int]:
        """
        Count one request for `key` against every (limit, seconds) rule.

        Returns None when allowed, else the seconds until the tightest blocking
        window ends. A refused request still counts, so hammering a closed door
        keeps it closed.
        """
        now = time.monotonic()
        retry_after = None
        with self._lock:
            self._sweep(now)
            for limit, seconds in rules:
                start, hits = self._windows.get((key, seconds), (now, 0))
                if now - start >= seconds:
                    start, hits = now, 0
                hits += 1
                self._windows[(key, seconds)] = (start, hits)
                if hits > limit:
                    wait = max(1, math.ceil(start + seconds - now))
                    retry_after = max(retry_after or 0, wait)
        return retry_after

    def _sweep(self, now: float) -> None:
        if now - self._last_sweep < self.SWEEP_EVERY_SECONDS:
            return
        self._last_sweep = now
        expired = [k for k, (start, _) in self._windows.items() if now - start >= k[1]]
        for k in expired:
            del self._windows[k]

    def reset(self) -> None:
        with self._lock:
            self._windows.clear()


limiter = RateLimiter()


def too_many_requests(retry_after: int) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail=f"Too many requests. Please try again in {retry_after} seconds.",
        headers={"Retry-After": str(retry_after)},
    )


def enforce(name: str, subject: str, setting: str) -> None:
    """
    Raise 429 when `subject` (an IP, email or user id) is over the limit in
    settings.<setting> for the action `name`. Does nothing when rate limiting
    is off or the setting is empty.
    """
    if not settings.RATE_LIMIT_ENABLED:
        return
    rules = parse_rate_limit(getattr(settings, setting))
    if not rules:
        return
    retry_after = limiter.hit(f"{name}:{subject}", rules)
    if retry_after is not None:
        raise too_many_requests(retry_after)


def limit_by_ip(name: str, setting: str):
    """Route dependency: the `setting` limit per client IP."""

    async def dependency(request: Request) -> None:
        enforce(name, f"ip:{client_ip(request)}", setting)

    return dependency

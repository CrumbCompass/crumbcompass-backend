"""
Test fixtures for the CrumbCompass API.

Tests run against a throwaway SQLite file with Supabase and Redis switched off.
The environment is set BEFORE the app is imported so the real DATABASE_URL in
.env can never be used (real env vars take precedence over .env).
"""
import os
import tempfile

_TMP_DIR = tempfile.mkdtemp(prefix="crumbcompass-tests-")
os.environ["DATABASE_URL"] = f"sqlite:///{os.path.join(_TMP_DIR, 'test.db')}"
os.environ["SUPABASE_URL"] = ""
os.environ["SUPABASE_KEY"] = ""
os.environ["REDIS_URL"] = ""
os.environ["ANTHROPIC_API_KEY"] = ""  # AI is faked per test (tests/test_ai_*.py)
os.environ["ENVIRONMENT"] = "test"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import settings  # noqa: E402

assert settings.DATABASE_URL.startswith("sqlite:///"), "Tests must never run against a real database"

from app.main import app  # noqa: E402  (import first: app.core.security has a circular import with app.api.deps)
from app.core.database import SessionLocal  # noqa: E402
from app.core.security import find_profile, get_current_auth_user, get_current_user_optional, get_review_author  # noqa: E402
from app.models import User  # noqa: E402
from app.utils.caching import cache  # noqa: E402
from app.core.rate_limit import limiter  # noqa: E402
from scripts.seed_local import seed  # noqa: E402
import app.models.user_models as _user_models  # noqa: E402

# Fast password hashing in tests (seeding hashes demo passwords on every test).
_user_models.bcrypt_hasher = _user_models.bcrypt_hasher.using(rounds=4)

ADMIN_EMAIL = "admin@example.dk"
USER_EMAIL = "maja.l@example.dk"  # seeded by scripts/seed_local.py


class _Auth:
    """Holds the email of the user the fake Supabase layer says is logged in."""

    email = None
    auth_id = None  # Supabase Auth user id in the token; None = token without id


def _fake_auth_user():
    from fastapi import HTTPException

    if _Auth.email is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return {"id": _Auth.auth_id, "email": _Auth.email, "user_metadata": {}}


def _fake_optional_user():
    if _Auth.email is None:
        return None
    db = SessionLocal()
    try:
        return find_profile(db, {"id": _Auth.auth_id, "email": _Auth.email})
    finally:
        db.close()


@pytest.fixture(autouse=True)
def fresh_db():
    """Rebuild and seed the SQLite DB for every test, and empty the cache."""
    seed()
    db = SessionLocal()
    db.add(User(username="admin", email=ADMIN_EMAIL, is_admin=True))
    db.commit()
    db.close()
    cache.clear_all()
    limiter.reset()
    _Auth.email = None
    _Auth.auth_id = None
    yield
    _Auth.email = None
    _Auth.auth_id = None


@pytest.fixture
def client():
    app.dependency_overrides[get_current_auth_user] = _fake_auth_user
    app.dependency_overrides[get_current_user_optional] = _fake_optional_user
    app.dependency_overrides[get_review_author] = _fake_optional_user
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def as_user():
    _Auth.email = USER_EMAIL


@pytest.fixture
def as_admin():
    _Auth.email = ADMIN_EMAIL


@pytest.fixture
def db():
    session = SessionLocal()
    yield session
    session.close()

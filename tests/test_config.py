"""Supabase key settings: only the new publishable/secret keys are accepted."""
import pytest
from pydantic import ValidationError

from app.core.config import Settings

LEGACY_JWT = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJyb2xlIjoiYW5vbiJ9.sig"


def make(**env):
    # _env_file=None: never read the developer's real .env in tests.
    return Settings(_env_file=None, DATABASE_URL="sqlite:///./unused.db", **env)


def test_publishable_and_secret_keys_are_accepted():
    s = make(SUPABASE_KEY="sb_publishable_abc", SUPABASE_SECRET_KEY="sb_secret_xyz")
    assert s.SUPABASE_KEY == "sb_publishable_abc"
    assert s.SUPABASE_SECRET_KEY == "sb_secret_xyz"


def test_empty_keys_are_allowed():
    s = make(SUPABASE_KEY="", SUPABASE_SECRET_KEY="")
    assert s.SUPABASE_KEY == "" and s.SUPABASE_SECRET_KEY == ""


@pytest.mark.parametrize("field", ["SUPABASE_KEY", "SUPABASE_SECRET_KEY"])
def test_legacy_jwt_keys_are_refused(field):
    with pytest.raises(ValidationError, match="legacy JWT key"):
        make(**{field: LEGACY_JWT})


def test_keys_in_the_wrong_slot_are_refused():
    with pytest.raises(ValidationError, match="must start with sb_publishable_"):
        make(SUPABASE_KEY="sb_secret_xyz")
    with pytest.raises(ValidationError, match="must start with sb_secret_"):
        make(SUPABASE_SECRET_KEY="sb_publishable_abc")


def test_legacy_service_role_name_is_no_longer_read(monkeypatch):
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "sb_secret_from_old_name")
    assert make().SUPABASE_SECRET_KEY == ""


PROD = dict(
    ENVIRONMENT="production",
    SUPABASE_URL="https://example.supabase.co",
    SUPABASE_KEY="sb_publishable_abc",
    SUPABASE_SECRET_KEY="sb_secret_xyz",
)


def test_production_starts_with_postgres_and_supabase():
    s = Settings(_env_file=None, DATABASE_URL="postgresql://u:p@host:5432/postgres", **PROD)
    assert s.ENVIRONMENT == "production"


def test_production_refuses_sqlite():
    with pytest.raises(ValidationError, match="postgresql"):
        Settings(_env_file=None, DATABASE_URL="sqlite:///./local.db", **PROD)


def test_production_refuses_missing_supabase_settings():
    env = {**PROD, "SUPABASE_SECRET_KEY": ""}
    with pytest.raises(ValidationError, match="SUPABASE_SECRET_KEY"):
        Settings(_env_file=None, DATABASE_URL="postgresql://u:p@host:5432/postgres", **env)

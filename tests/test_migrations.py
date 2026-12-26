"""
Alembic migrations (B-3).

Every test runs on its own throwaway SQLite file. Set MIGRATIONS_TEST_DATABASE_URL
to an EMPTY PostgreSQL database to run the same checks there too (CI does).
"""
import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.autogenerate import compare_metadata
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect, text

from app.core.database import Base
import app.models  # noqa: F401

BACKEND_ROOT = Path(__file__).resolve().parent.parent
BASELINE = "66ecb76f2038"  # also the revision already recorded in the live database


def _config(url: str, **x_args: str) -> Config:
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.attributes["database_url"] = url
    cfg.cmd_opts = type("Opts", (), {"x": [f"{k}={v}" for k, v in x_args.items()]})()
    return cfg


def _urls(tmp_path):
    urls = [f"sqlite:///{tmp_path / 'migrations.db'}"]
    pg = os.environ.get("MIGRATIONS_TEST_DATABASE_URL")
    if pg:
        assert "supabase" not in pg, "MIGRATIONS_TEST_DATABASE_URL must be a throwaway database"
        urls.append(pg)
    return urls


@pytest.fixture(params=["sqlite", "postgresql"])
def db_url(request, tmp_path):
    urls = {u.split(":")[0].split("+")[0]: u for u in _urls(tmp_path)}
    if request.param not in urls:
        pytest.skip("MIGRATIONS_TEST_DATABASE_URL not set")
    url = urls[request.param]
    yield url
    # Leave the database empty for the next test.
    engine = create_engine(url)
    with engine.begin() as conn:
        Base.metadata.drop_all(conn)
        conn.execute(text("DROP TABLE IF EXISTS alembic_version"))
    engine.dispose()


def test_single_head_is_the_baseline_ancestor():
    script = ScriptDirectory.from_config(_config("sqlite://"))
    heads = script.get_heads()
    assert len(heads) == 1, f"Multiple Alembic heads, merge them: {heads}"
    assert BASELINE in {rev.revision for rev in script.walk_revisions()}


def test_upgrade_head_matches_models(db_url):
    """If this fails, a model changed without a migration: run alembic revision --autogenerate."""
    command.upgrade(_config(db_url), "head")
    engine = create_engine(db_url)
    with engine.connect() as conn:
        ctx = MigrationContext.configure(conn, opts={"compare_type": True})
        diff = compare_metadata(ctx, Base.metadata)
    engine.dispose()
    assert diff == [], f"Models and migrations differ: {diff}"


def test_baseline_downgrade_refuses_without_opt_in(db_url):
    command.upgrade(_config(db_url), "head")
    with pytest.raises(RuntimeError, match="allow_drop_all"):
        command.downgrade(_config(db_url), "base")
    engine = create_engine(db_url)
    assert "bakery" in inspect(engine).get_table_names()
    engine.dispose()


def test_downgrade_base_and_upgrade_again(db_url):
    command.upgrade(_config(db_url), "head")
    command.downgrade(_config(db_url, allow_drop_all="yes"), "base")
    engine = create_engine(db_url)
    assert set(inspect(engine).get_table_names()) <= {"alembic_version"}
    engine.dispose()
    command.upgrade(_config(db_url), "head")


def test_anon_and_authenticated_get_no_grants(tmp_path):
    """Issue #45: Supabase's default grants to anon/authenticated are revoked, now and for new tables."""
    pg = os.environ.get("MIGRATIONS_TEST_DATABASE_URL")
    if not pg:
        pytest.skip("MIGRATIONS_TEST_DATABASE_URL not set")
    assert "supabase" not in pg, "MIGRATIONS_TEST_DATABASE_URL must be a throwaway database"
    engine = create_engine(pg)
    with engine.begin() as conn:
        for role in ("anon", "authenticated"):  # fixed names, not user input
            if not conn.execute(text("SELECT 1 FROM pg_roles WHERE rolname = :r"), {"r": role}).scalar():
                conn.execute(text("CREATE ROLE " + role + " NOLOGIN"))
        # What Supabase sets up: new objects in public are open to both roles.
        conn.execute(text("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO anon, authenticated"))
        conn.execute(text("ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO anon, authenticated"))
    try:
        command.upgrade(_config(pg), "head")
        with engine.begin() as conn:
            conn.execute(text("CREATE TABLE public.grant_probe (id serial PRIMARY KEY)"))
            rows = conn.execute(text(
                "SELECT c.relname, r.rolname, has_table_privilege(r.rolname, c.oid, 'SELECT'), "
                "       has_table_privilege(r.rolname, c.oid, 'INSERT, UPDATE, DELETE') "
                "FROM pg_class c, pg_roles r "
                "WHERE c.relnamespace = 'public'::regnamespace AND c.relkind = 'r' "
                "  AND r.rolname IN ('anon', 'authenticated')"
            )).all()
            seqs = conn.execute(text(
                "SELECT c.relname, r.rolname FROM pg_class c, pg_roles r "
                "WHERE c.relnamespace = 'public'::regnamespace AND c.relkind = 'S' "
                "  AND r.rolname IN ('anon', 'authenticated') "
                "  AND has_sequence_privilege(r.rolname, c.oid, 'USAGE, SELECT, UPDATE')"
            )).all()
        assert any(r[0] == "grant_probe" for r in rows)  # a table made after the migration is covered too
        open_tables = [r for r in rows if r[2] or r[3]]
        assert open_tables == [], f"anon/authenticated still have table privileges: {open_tables}"
        assert seqs == [], f"anon/authenticated still have sequence privileges: {seqs}"
    finally:
        with engine.begin() as conn:
            conn.execute(text("DROP TABLE IF EXISTS public.grant_probe"))
            conn.execute(text("ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM anon, authenticated"))
            conn.execute(text("ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON SEQUENCES FROM anon, authenticated"))
            Base.metadata.drop_all(conn)
            conn.execute(text("DROP TABLE IF EXISTS alembic_version"))
        engine.dispose()

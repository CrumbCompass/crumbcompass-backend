"""
Alembic environment for crumbcompass-backend.

The target database is settings.DATABASE_URL (from the environment or .env),
the same one the app uses. With the default .env that is the REAL Supabase
database, so the target host is logged before anything runs. Point it
elsewhere with e.g. DATABASE_URL=sqlite:///./local.db alembic upgrade head.
"""
from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool
from sqlalchemy.engine import make_url

from app.core.config import settings
from app.core.database import Base
import app.models  # noqa: F401  (registers every table on Base.metadata)

config = context.config
if config.config_file_name is not None:
    # Keep the app's loggers alive when Alembic runs inside the app or pytest.
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def _database_url() -> str:
    # Tests (and callers embedding Alembic) can pass a URL via the Config object.
    return config.attributes.get("database_url") or settings.DATABASE_URL


def _describe(url: str) -> str:
    u = make_url(url)
    if u.get_backend_name() == "sqlite":
        return f"sqlite ({u.database})"
    return f"{u.get_backend_name()} on {u.host}:{u.port or ''}/{u.database}"


def _configure_kwargs(url: str) -> dict:
    return dict(
        target_metadata=target_metadata,
        compare_type=True,
        # SQLite can't ALTER most things; batch mode recreates the table instead.
        render_as_batch=make_url(url).get_backend_name() == "sqlite",
    )


def run_migrations_offline() -> None:
    """Emit SQL to stdout (alembic upgrade head --sql) without connecting."""
    url = _database_url()
    context.configure(url=url, literal_binds=True, dialect_opts={"paramstyle": "named"}, **_configure_kwargs(url))
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    url = _database_url()
    print(f"[alembic] target database: {_describe(url)}")
    connectable = config.attributes.get("connection")
    if connectable is not None:
        context.configure(connection=connectable, **_configure_kwargs(url))
        with context.begin_transaction():
            context.run_migrations()
        return

    engine = create_engine(url, poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, **_configure_kwargs(url))
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

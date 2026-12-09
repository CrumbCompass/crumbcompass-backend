# crumbcompass-backend

The CrumbCompass REST API: FastAPI + SQLAlchemy on Supabase Postgres, Supabase Auth for users, optional Redis cache. Serves `crumbcompass-web` under `/api/v1`.

@../crumbcompass-docs/claude/WORKFLOW.md

## Commands

- `python3.11 -m venv venv && source venv/bin/activate && pip install -r requirements.txt`: set up (Python 3.11 matches the Dockerfile and CI).
- `uvicorn app.main:app --reload --port 8000`: run. Swagger at http://localhost:8000/docs, health at `/health`.
- `pytest`: the test suite. It forces SQLite and stubs Supabase (`tests/conftest.py`), so it needs no secrets and never touches the real database.

**Checks before a PR:** `pytest` (CI runs the same). New or changed routes need a test.

## Layout

| Path | Holds |
|---|---|
| `app/main.py` | App setup, router mounted at `/api/v1`, `/health` |
| `app/api/v1/endpoints/` | Routes per resource: `auth`, `bakeries`, `categories`, `products`, `reviews`, `users` |
| `app/schemas/` | Pydantic request/response models: the API contract the web relies on |
| `app/models/` | SQLAlchemy tables |
| `app/core/` | `config.py` (settings from env), `database.py`, `security.py` (Supabase Auth) |
| `app/utils/` | Caching, logging, validators |
| `scripts/seed_local.py` | Seeds a local DB. **Drops every table first.** |
| `tests/` | Pytest + FastAPI `TestClient` |

## Database safety

- `.env` points at the **real Supabase Postgres**. Running the app, a script or a one-off query with the default env writes to production data.
- For anything local, override it: `DATABASE_URL=sqlite:///./local.db`.
- `seed_local` without a SQLite `DATABASE_URL` is blocked by the guard hook (`.claude/hooks/guard.sh`).
- There are **no migrations yet** (STATUS task B-3): tables are created at startup. Any change to a model's columns needs a plan agreed with a human before you write it.

## Pitfalls

- **Route order:** declare fixed paths (`/top`, `/stats`, `/search`) **before** `/{id}`, or FastAPI matches the id route and returns 422.
- **Trailing slashes:** collection routes are registered both with and without the slash (`""` and `"/"`). Keep that pattern for new collections.
- **Supabase Auth** goes through stateless `httpx` calls in `app/core/security.py`, with one request per call. Don't introduce a shared, session-holding Supabase client; it leaks sessions between users under concurrency.
- **The web depends on response shapes.** If you change a schema in `app/schemas/`, update `crumbcompass-web` (services/models) in a linked PR.

## Skills

Use `supabase` for any Supabase Auth/API work and `supabase-postgres-best-practices` for any table, query, index or migration work. Both are committed in `.claude/skills/`. Their `supabase` CLI and migration-folder advice assumes a Supabase CLI project; this repo doesn't have one yet, so treat that part as guidance for B-3, not current practice.

# crumbcompass-backend

The CrumbCompass REST API: FastAPI + SQLAlchemy on Supabase Postgres, Supabase Auth for users, optional Redis cache. Serves `crumbcompass-web` under `/api/v1`.

@../crumbcompass-docs/claude/WORKFLOW.md

**Public repo: nothing attack-relevant.** Never put secrets, login details (usernames, login mechanics, lockout limits, code windows), internal IDs (Supabase, Render, Vercel, Cloudflare), the alert topic, database roles or hosts, or any config that maps out how to attack production in a file, commit message, PR or issue. Secret *names* are fine, values never. Details go in the private `crumbcompass-docs`; link to them by name. Full rule: `crumbcompass-docs/claude/WORKFLOW.md`.

## Commands

- `python3.11 -m venv venv && source venv/bin/activate && pip install -r requirements.txt`: set up (Python 3.11 matches the Dockerfile and CI).
- `uvicorn app.main:app --reload --port 8000`: run. Swagger at http://localhost:8000/docs, health at `/health`.
- `pytest`: the test suite. It forces SQLite and stubs Supabase (`tests/conftest.py`), so it needs no secrets and never touches the real database.

- `ruff check .`: lint (rules in `ruff.toml`). `pip install ruff==0.17.7` to match CI.

**Checks before a PR:** `ruff check . && pytest` (CI runs the same). New or changed routes need a test.

**Branches:** `main` is staging (Render deploys it after checks pass). `production` is production: a release is a PR from `main` into `production` (the `Release` check refuses any other source), and merging it deploys. Never open a feature PR into `production`. A merge into `production` runs migrations against the real database, so only Morten or Vincent merge it.

CI also runs `.github/workflows/security.yml` on every PR: `pip-audit` (vulnerable dependencies), `bandit` and `semgrep` (code), `gitleaks` (secrets in the whole history) and a Docker build with a `/health` smoke test and a Grype image scan. All of them must pass. `.gitleaks.toml` adds our own rules (hard-coded passwords, Supabase/Vercel/Render/Cloudflare ids, alert-topic URLs): a hit fails the PR. Move the value to a secret or repo variable; the rules are general patterns, so never put an exact value in one. A new advisory against an existing dependency turns them red too: upgrade the package in `requirements.txt` and run `pytest`.

## Layout

| Path | Holds |
|---|---|
| `app/main.py` | App setup, router mounted at `/api/v1`, `/health` |
| `app/api/v1/endpoints/` | Routes per resource: `ai` (scheduled AI jobs, usage), `auth`, `bakeries`, `categories`, `products`, `reviews`, `users` |
| `app/schemas/` | Pydantic request/response models: the API contract the web relies on |
| `app/models/` | SQLAlchemy tables |
| `app/core/` | `config.py` (settings from env), `database.py`, `security.py` (auth dependencies), `auth_provider.py` (login provider interface), `supabase_auth.py` (Supabase Auth, the only file that knows Supabase's auth API), `monitoring.py` (Sentry error reports, off without `SENTRY_DSN`; collects no personal data) |
| `app/utils/` | Caching, logging, validators |
| `alembic/` | Migrations (`versions/`) and how to write them (`README.md`) |
| `render.yaml`, `scripts/start.sh` | Render Blueprint: staging (deploys itself after checks pass) and production (`crumbcompass-api`, tracks the `production` branch: `.github/workflows/deploy-production.yml` deploys every push to it once its checks pass; free plan, so migrations run on start like staging). Container start command (`PORT`, `WEB_CONCURRENCY`, `RUN_MIGRATIONS_ON_START`) |
| `scripts/seed_local.py` | Seeds a local DB. **Drops every table first.** |
| `tests/` | Pytest + FastAPI `TestClient` |

## Database safety

- `.env` points at the **real Supabase Postgres**. Running the app, a script or a one-off query with the default env writes to production data.
- For anything local, override it: `DATABASE_URL=sqlite:///./local.db`.
- `seed_local` without a SQLite `DATABASE_URL` is blocked by the guard hook (`.claude/hooks/guard.sh`).
- The schema is owned by **Alembic**: every model change ships with a migration in `alembic/versions/`. Follow [`alembic/README.md`](alembic/README.md). `alembic` also reads `DATABASE_URL`, so override it before any command; never run `upgrade`/`stamp` against the real database without a human's OK.

## Pitfalls

- **Route order:** declare fixed paths (`/top`, `/stats`, `/search`) **before** `/{id}`, or FastAPI matches the id route and returns 422.
- **Trailing slashes:** collection routes are registered both with and without the slash (`""` and `"/"`). Keep that pattern for new collections.
- **Supabase Auth** goes through stateless `httpx` calls in `app/core/supabase_auth.py`, behind the `AuthProvider` interface (`app/core/auth_provider.py`); routes use `auth_client` from `security.py`, never Supabase directly, with one request per call. Don't introduce a shared, session-holding Supabase client; it leaks sessions between users under concurrency.
- **Login tokens are checked locally** against the project's public keys (JWKS, ES256), not with a Supabase call per request. Legacy HS256 tokens and an unreachable key set fall back to `GET /auth/v1/user`. A token stays valid until it expires (1 hour) even after logout.
- **Rate limits** live in `app/core/rate_limit.py` (limits in `config.py`, `RATE_LIMIT_*`): a per-IP default on every `/api` request, plus `enforce(...)` / `limit_by_ip(...)` on login, signup, password reset, refresh, password change, review writes, account deletion and data export. Counters are in process memory, which only holds with one worker on one instance; move them to Redis before scaling out. Get the visitor's IP with `client_ip(request)`, never `X-Forwarded-For` or `request.client` (both can be forged). A new public write route needs its own limit.
- **Password rule:** every new password (`NewPassword` in `app/schemas/user.py`, rule in `app/utils/validators.py`) must have 8+ characters with a lowercase letter, an uppercase letter, a number and a symbol, the same as the live Supabase project's setting (crumbcompass-docs `LOCK-IN.md`). Change all three together: Supabase, this rule, and the web's copy (`crumbcompass-web/src/models/password.js`).
- **Avoid vendor lock-in** (crumbcompass-docs `LOCK-IN.md`): keep provider-specific code in one module behind a neutral interface, and neutral names in the schema (`user.auth_user_id`, not `supabase_user_id`).
- **Monitoring:** `.github/workflows/uptime.yml` checks production (schedule and reasoning: crumbcompass-docs `DEPLOY.md`, "Monitoring") and pushes a phone alert on a change. Don't make the API check more frequent: it would keep the free instance awake all month. Keep `data_collection` in `app/core/monitoring.py` strict (no user info, headers, bodies, local variables or AI prompts).
- **The web depends on response shapes.** If you change a schema in `app/schemas/`, update `crumbcompass-web` (services/models) in a linked PR.
- **`/api/v1` only grows.** Add fields and routes; never remove, rename or change the type of one, because the phone apps keep running old versions for months. A breaking change goes to `/api/v2`, and v1 keeps working for an announced period. The `api contract` check (`ci.yml`) compares the OpenAPI schema with the target branch and fails a PR that breaks this. It can't see routes without a response model (login, refresh, stats and others): be careful there yourself, and give new routes a `response_model`.

## Skills

Use `supabase` for any Supabase Auth/API work and `supabase-postgres-best-practices` for any table, query, index or migration work. Both are committed in `.claude/skills/`. Their `supabase` CLI and migration-folder advice assumes a Supabase CLI project; this repo doesn't have one yet, so treat that part as guidance for B-3, not current practice.

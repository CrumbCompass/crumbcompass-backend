# CrumbCompass Backend (FastAPI)

FastAPI backend for the CrumbCompass bakery review system.

**Status**: v1.0 is live: production (`crumbcompass-api`, `api.crumbcompass.dk`) and staging (`crumbcompass-api-staging`) run on Render (Frankfurt), each with its own Supabase project. Hosting: [crumbcompass-docs `DEPLOY.md`](https://github.com/CrumbCompass/crumbcompass-docs/blob/main/DEPLOY.md); CI checks: [`CI.md`](https://github.com/CrumbCompass/crumbcompass-docs/blob/main/CI.md); open work: [this repo's issues](https://github.com/CrumbCompass/crumbcompass-backend/issues).

---

## 🎯 Migration Status

### ✅ Completed (100%)
- [x] Backend code extracted with git history (460 commits)
- [x] FastAPI project structure created
- [x] Core configuration files (config, database, security)
- [x] All 5 Pydantic schemas (Bakery, Product, Review, Category, User)
- [x] All 6 FastAPI routers migrated (62 endpoints total)
- [x] Supabase Auth integration complete
- [x] All models migrated to SQLAlchemy 2.x (2.1, psycopg 3 driver)
- [x] Caching infrastructure (Redis + in-memory fallback)
- [x] Validators utility module
- [x] Structured logging with file rotation
- [x] Flask-era URL aliases removed (web calls `/api/v1` directly)
- [x] Test suite (pytest, SQLite, no network)
- [x] Auto-generated API documentation

---

## 🏗️ Project Structure

```
crumbcompass-backend-new/
├── app/                            # FastAPI application
│   ├── __init__.py
│   ├── main.py                     # FastAPI app entry point
│   │
│   ├── api/
│   │   ├── deps.py                 # Common dependencies
│   │   └── v1/
│   │       ├── router.py           # Main API router
│   │       └── endpoints/          # API endpoints (6 routers, 62 endpoints)
│   │           ├── auth.py         # 6 endpoints
│   │           ├── bakeries.py     # 10 endpoints
│   │           ├── categories.py   # 14 endpoints
│   │           ├── products.py     # 11 endpoints
│   │           ├── reviews.py      # 12 endpoints
│   │           └── users.py        # 9 endpoints
│   │
│   ├── core/                       # Core configuration
│   │   ├── config.py               # Pydantic Settings
│   │   ├── database.py             # SQLAlchemy 2.0 setup
│   │   ├── security.py             # Auth dependencies (auth_client)
│   │   ├── auth_provider.py        # Login provider interface
│   │   └── supabase_auth.py        # Supabase Auth implementation
│   │
│   ├── models/                     # SQLAlchemy models (5 files)
│   │   ├── bakery_models.py
│   │   ├── category_models.py
│   │   ├── product_models.py
│   │   ├── review_models.py
│   │   └── user_models.py
│   │
│   ├── schemas/                    # Pydantic schemas (5 files, 23 variants)
│   │   ├── bakery.py
│   │   ├── category.py
│   │   ├── product.py
│   │   ├── review.py
│   │   └── user.py
│   │
│   └── utils/                      # Utilities
│       ├── caching.py              # Redis + in-memory cache
│       ├── logging.py              # Structured logging
│       └── validators.py           # Input validation
│
├── logs/                           # Application logs (auto-created)
├── requirements.txt                # Python dependencies
├── .env                            # Environment variables (gitignored)
├── .env.example                    # Environment template
└── README-FASTAPI.md               # This file
```

---

## 🚀 Quick Start

### Prerequisites
- Python 3.11+
- PostgreSQL (via Supabase)
- Redis (optional - falls back to in-memory cache)

### 1. Create Virtual Environment

```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Set Up Environment Variables

```bash
cp .env.example .env
# Edit .env with your Supabase credentials
```

Required variables:
```env
DATABASE_URL=postgresql://postgres:[PASSWORD]@db.[PROJECT-REF].supabase.co:5432/postgres
SUPABASE_URL=https://[PROJECT-REF].supabase.co
SUPABASE_KEY=[PUBLISHABLE-KEY, sb_publishable_...]
SUPABASE_SECRET_KEY=[SECRET-KEY, sb_secret_..., server only]
SECRET_KEY=[RANDOM-SECRET]
BACKEND_CORS_ORIGINS=["http://localhost:5173"]
```

### 4. Run Development Server

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### 5. Access API Documentation

- **Swagger UI**: http://localhost:8000/api/v1/docs
- **ReDoc**: http://localhost:8000/api/v1/redoc
- **OpenAPI JSON**: http://localhost:8000/api/v1/openapi.json

---

## 📋 What Changed from Legacy Backend

### Framework Migration
- **Flask** → **FastAPI**
- **Blueprints** → **APIRouter**
- **Flask-SQLAlchemy** → **SQLAlchemy 2.0**
- **Marshmallow** → **Pydantic**
- **Flask-JWT-Extended** → **Supabase Auth**

### Key Improvements
1. ✅ **Async Support** - FastAPI supports async/await
2. ✅ **Type Safety** - Full type hints with Pydantic
3. ✅ **Auto Documentation** - OpenAPI/Swagger generated automatically
4. ✅ **Better Auth** - Supabase handles passwords, tokens, email verification
5. ✅ **Better Database** - PostgreSQL instead of SQLite
6. ✅ **API Versioning** - All endpoints under `/api/v1`
7. ✅ **Dependency Injection** - Clean, testable code
8. ✅ **Performance** - Redis caching with fallback

### No Flask-era aliases
The old Flask URLs (`/bakeries/create`, `/bakeryreviews/*`, ...) have been removed.
All clients call the `/api/v1` routes listed below. Collection routes also answer
without the trailing slash (`/api/v1/bakeries` and `/api/v1/bakeries/`), so no redirect occurs.

**See [COMPLETE_MISSING_FEATURES.md](COMPLETE_MISSING_FEATURES.md) for detailed comparison**

---

## 📝 API Endpoints (62 Total)

### Authentication (6 endpoints)
- `POST /api/v1/auth/register` - Register new user
- `POST /api/v1/auth/login` - Login user
- `POST /api/v1/auth/logout` - Logout (placeholder)
- `GET /api/v1/auth/profile` - Get current user
- `POST /api/v1/auth/refresh` - Refresh token (delegated to frontend)
- `POST /api/v1/auth/forgot-password` - Email a password reset link
- `POST /api/v1/auth/reset-password` - Set a new password with the token from that link (`{access_token, new_password}`)

### Bakeries (10 endpoints)
- `GET /api/v1/bakeries/` - List bakeries (with filters)
- `GET /api/v1/bakeries/top` - Top rated bakeries
- `GET /api/v1/bakeries/{id}` - Get bakery by ID
- `GET /api/v1/bakeries/{id}/stats` - Get bakery stats
- `GET /api/v1/bakeries/stats?ids=1,2,3` - Bulk stats
- `GET /api/v1/bakeries/{id}/products` - Get bakery products
- `GET /api/v1/bakeries/?search=term` - Search bakeries
- `POST /api/v1/bakeries/` - Create bakery (admin)
- `PATCH /api/v1/bakeries/{id}` - Update bakery (admin)
- `DELETE /api/v1/bakeries/{id}` - Delete bakery (admin)

### Products (11 endpoints)
- `GET /api/v1/products/` - List products
- `GET /api/v1/products/top` - Top rated products
- `GET /api/v1/products/{id}` - Get product by ID
- `GET /api/v1/products/{id}/stats` - Get product stats
- `GET /api/v1/products/bakery/{bakery_id}` - Products by bakery
- `GET /api/v1/products/category/{category_id}` - Products by category
- `GET /api/v1/products/subcategory/{subcategory_id}` - Products by subcategory
- `GET /api/v1/products/search/?q=term` - Search products
- `POST /api/v1/products/` - Create product (admin)
- `PATCH /api/v1/products/{id}` - Update product (admin)
- `DELETE /api/v1/products/{id}` - Delete product (admin)

### Reviews (12 endpoints)
- `GET /api/v1/reviews/bakery` - List bakery reviews
- `GET /api/v1/reviews/bakery/bakery/{bakery_id}` - Reviews for bakery
- `GET /api/v1/reviews/bakery/user/{user_id}` - User's bakery reviews
- `POST /api/v1/reviews/bakery` - Create bakery review (auth optional)
- `PATCH /api/v1/reviews/bakery/{review_id}` - Update bakery review (owner/admin)
- `DELETE /api/v1/reviews/bakery/{review_id}` - Delete bakery review (owner/admin)
- `GET /api/v1/reviews/product` - List product reviews
- `GET /api/v1/reviews/product/product/{product_id}` - Reviews for product
- `GET /api/v1/reviews/product/user/{user_id}` - User's product reviews
- `POST /api/v1/reviews/product` - Create product review (auth optional)
- `PATCH /api/v1/reviews/product/{review_id}` - Update product review (owner/admin)
- `DELETE /api/v1/reviews/product/{review_id}` - Delete product review (owner/admin)

### Categories (14 endpoints)
- `GET /api/v1/categories/` - List categories
- `GET /api/v1/categories/{id}` - Get category by ID
- `GET /api/v1/categories/{id}/subcategories` - Get subcategories
- `GET /api/v1/categories/subcategories/all` - All subcategories
- `GET /api/v1/categories/subcategories/{id}` - Get subcategory
- `POST /api/v1/categories/` - Create category (admin)
- `PATCH /api/v1/categories/{id}` - Update category (admin)
- `DELETE /api/v1/categories/{id}` - Delete category (admin)
- `POST /api/v1/categories/subcategories` - Create subcategory (admin)
- `PATCH /api/v1/categories/subcategories/{id}` - Update subcategory (admin)
- `DELETE /api/v1/categories/subcategories/{id}` - Delete subcategory (admin)

### Users (9 endpoints)
- `GET /api/v1/users/` - List all users (admin)
- `GET /api/v1/users/search` - Search users (admin)
- `GET /api/v1/users/{user_id}` - Get user profile (auth)
- `PATCH /api/v1/users/{user_id}` - Update user (owner/admin)
- `DELETE /api/v1/users/{user_id}` - Delete user, their login and reviews (admin)
- `POST /api/v1/users/{user_id}/delete-account` - Delete your own account, asks for the password (owner)
- `GET /api/v1/users/{user_id}/export` - Download your own profile and reviews (owner)
- `POST /api/v1/users/{user_id}/change-password` - Change password (owner)

---

## 🔧 Development

### Run Tests

```bash
pip install -r requirements.txt
pytest            # ~50 tests, about 4 seconds
```

How the suite works (`tests/`):

- Runs against a throwaway SQLite file seeded by `scripts/seed_local.py` before every test.
  `tests/conftest.py` sets `DATABASE_URL` to SQLite **before** the app is imported and asserts it,
  so the real database in `.env` is never touched. No `.env`, network or Supabase needed.
- Supabase is replaced by a FastAPI dependency override. Use the `as_user` or `as_admin` fixtures
  to call routes as a logged-in user (`maja.l@example.dk`) or an admin (`admin@example.dk`).
- Every route the web client calls should have a test. Add one with each fix.

> Never run `scripts/seed_local.py` against the real database: it drops every table.
> Locally, always use `DATABASE_URL=sqlite:///./local.db python -m scripts.seed_local`.

### Run with Coverage

```bash
pytest --cov=app --cov-report=html
```

### Code Formatting

```bash
pip install ruff
ruff format .
ruff check .
```

### View Logs

```bash
tail -f logs/crumbcompass.log        # Main log
tail -f logs/crumbcompass_errors.log # Error log
```

---

## 🗄️ Database

### Using Supabase PostgreSQL

1. Create project at [supabase.com](https://supabase.com)
2. Copy database URL from Settings → Database
3. Add to `.env` as `DATABASE_URL`

### Migrations

The schema is owned by Alembic (`alembic/versions/`); every model change ships with a migration. How to write one: [`alembic/README.md`](alembic/README.md). `alembic` reads `DATABASE_URL`, so override it for local work (`DATABASE_URL=sqlite:///./local.db alembic upgrade head`) and never run `upgrade`/`stamp` against the real database without a human's OK. On Render the container runs `alembic upgrade head` before starting (`RUN_MIGRATIONS_ON_START=1`, `scripts/start.sh`).

---

## 🔐 Authentication

Uses **Supabase Auth** for:
- Email/password authentication
- JWT token management
- Password reset workflows
- Email verification
- Social logins (future)

### Auth Flow
1. Frontend sends credentials to `/api/v1/auth/login`
2. Backend validates with Supabase
3. Supabase returns `access_token` + `refresh_token`
4. Frontend stores tokens
5. Frontend sends `Authorization: Bearer <token>` header
6. Backend validates with Supabase for protected routes

---

## 🚀 Performance Features

### Caching
- **Redis** backend (if `REDIS_URL` configured)
- **In-memory** fallback (automatic if Redis unavailable)
- Cache decorators: `@cached(ttl=60)` or `@cache_endpoint(ttl=60)`
- Model-based cache invalidation

### Database
- N+1 query prevention via `joinedload()`
- Pagination on list endpoints
- Indexed columns (name, zip_code, foreign keys)

### Logging
- Rotating file logs (10MB × 10 backups)
- Request/response logging with duration
- Error tracking with stack traces

---

## 🌍 Environment Variables

| Variable | Required | Description | Example |
|----------|----------|-------------|---------|
| `DATABASE_URL` | Yes | PostgreSQL connection | `postgresql://...` |
| `SUPABASE_URL` | Yes | Supabase project URL | `https://xxx.supabase.co` |
| `SUPABASE_KEY` | Yes | Supabase publishable key. Legacy `eyJ...` keys are refused at startup | `sb_publishable_...` |
| `SUPABASE_SECRET_KEY` | Not yet (admin user creation, C-1) | Supabase secret key, server only | `sb_secret_...` |
| `SECRET_KEY` | Yes | App secret key | Random string |
| `BACKEND_CORS_ORIGINS` | Yes | Allowed origins | `["http://localhost:5173"]` |
| `REDIS_URL` | No | Redis cache URL | `redis://localhost:6379/0` |
| `ENVIRONMENT` | No | Environment name | `development` or `production` |
| `ANTHROPIC_API_KEY` | No (AI off when empty) | Anthropic API key for AI review moderation and summaries, server only. Empty: reviews only get the local filter, no summaries | `sk-ant-...` |
| `AI_JOBS_TOKEN` | No | Shared secret the scheduler sends as `X-Job-Token` to `POST /ai/jobs/{hourly,daily}`. Empty: only admins can run the jobs | `openssl rand -hex 32` |
| `AI_MODERATION_MODEL` | No | Model that checks published reviews every hour | `claude-haiku-5-5` (default) |
| `AI_MODERATION_CHUNK_SIZE` / `AI_MODERATION_MAX_PER_RUN` | No | Reviews per moderation request / per hourly run | `25` / `500` (defaults) |
| `MODERATION_BLOCKLIST` | No | Extra words the local filter holds a review for, comma-separated | `word1,word2` |
| `AI_SUMMARY_MODEL` | No | Model that writes the per-bakery/product summary | `claude-haiku-5-5` (default) |
| `AI_SUMMARY_MIN_REVIEWS` | No | Approved reviews needed before a summary is made | `3` (default) |

### AI review moderation and summaries (A-2, A-3, A-5)

No AI runs while a user waits. Everything is in `app/services/ai_reviews.py`.

- **On write:** a new review, or an author's edit of its text, goes through a local filter (`app/services/local_moderation.py`: links, email addresses, phone numbers, promo codes, blocked words, gibberish). A match is saved with `status: "pending"` and a `filter: ...` reason; everything else is published at once.
- **Hourly AI check:** `POST /ai/jobs/hourly` sends every published review the AI has not seen (`ai_checked_at` is NULL) to `AI_MODERATION_MODEL`, up to 25 per request. Abuse, personal data, spam and off-topic text are moved to `pending` with an `AI: ...` reason. Pending reviews stay hidden (lists, ratings, top lists) until an admin calls `POST /reviews/{bakery|product}/{id}/approve` (or `/reject`); the queue is `GET /reviews/moderation`. A failed request leaves the reviews unchecked for the next run.
- **Daily summaries:** `POST /ai/jobs/daily` submits one Message Batches API batch (half price) for every bakery and product whose approved reviews changed. The next hourly run that finds the batch finished stores the results in `review_summary`, read by `GET /reviews/summary/{bakery|product}/{id}`. So a summary can be up to about a day old. An admin can start the same job with `POST /reviews/summaries/refresh`.
- **Triggering:** `.github/workflows/ai-jobs.yml` calls both endpoints on a schedule with `X-Job-Token: $AI_JOBS_TOKEN` (Render's free plan has no cron, and a sleeping free instance can't run an in-process timer). A logged-in admin can call them too.
- **Usage:** every run stores its tokens and an estimated cost in `ai_usage`. `GET /ai/usage?days=30` (admin) totals them per job and per day; the same numbers are in the job's response and the logs.

---

## 📦 Dependencies

### Core
- **fastapi** - Modern web framework
- **uvicorn** - ASGI server
- **pydantic** - Data validation
- **pydantic-settings** - Settings management

### Database
- **sqlalchemy** - ORM
- **psycopg** (v3) - PostgreSQL driver
- **supabase** - Supabase client

### Utilities
- **redis** - Caching backend
- **python-jose** - JWT handling
- **passlib** - Password hashing
- **email-validator** - Email validation

### Development
- **pytest** - Testing
- **httpx** - Test client
- **ruff** - Linting/formatting

---

## 🚢 Deployment

Staging runs on Render from the Blueprint in [`render.yaml`](render.yaml): a free Frankfurt Docker service, `crumbcompass-api-staging`, that deploys itself after the GitHub checks pass on `main`, runs migrations on start and is health-checked on `/health`. Secrets (`DATABASE_URL`, `SUPABASE_*`, `ANTHROPIC_API_KEY`, `BACKEND_CORS_ORIGINS`, ...) are set in the Render dashboard, never in the repo. Full setup and the production plan: [crumbcompass-docs `DEPLOY.md`](https://github.com/CrumbCompass/crumbcompass-docs/blob/main/DEPLOY.md) and [`CI.md`](https://github.com/CrumbCompass/crumbcompass-docs/blob/main/CI.md).

---

## 📚 Documentation

### Directory-Specific Guides
- [Endpoints README](app/api/v1/endpoints/README.md) - API endpoints

### Other guides
- [alembic/README.md](alembic/README.md) - Schema migrations
- [DOCKER.md](DOCKER.md) - Running in Docker

### External Resources
- [FastAPI Documentation](https://fastapi.tiangolo.com/)
- [Pydantic Documentation](https://docs.pydantic.dev/)
- [SQLAlchemy 2.1 Documentation](https://docs.sqlalchemy.org/en/21/)
- [Supabase Documentation](https://supabase.com/docs)

---

## 🤝 Contributing

DTU student project. Team: MortenBeck + 3 collaborators

### Workflow
The shared workflow (branches, checks, who merges) is in [crumbcompass-docs `claude/WORKFLOW.md`](https://github.com/CrumbCompass/crumbcompass-docs/blob/main/claude/WORKFLOW.md). In short: branch, add a test for every new or changed route, run `ruff check . && pytest`, open a PR, and Morten or Vincent merges once CI is green. Code or infra changes update the docs in the same piece of work.

---

## 🔗 Related Repositories

- **Frontend**: [crumbcompass-web](https://github.com/CrumbCompass/crumbcompass-web)
- **E2E tests**: [crumbcompass-e2e-tests](https://github.com/CrumbCompass/crumbcompass-e2e-tests)
- **Docs**: [crumbcompass-docs](https://github.com/CrumbCompass/crumbcompass-docs)
- **iOS**: [crumbcompass-ios](https://github.com/CrumbCompass/crumbcompass-ios)
- **Android**: [crumbcompass-android](https://github.com/CrumbCompass/crumbcompass-android)

---

## 📧 Contact

- **Email**: s224572@dtu.dk
- **GitHub**: [@MortenBeck](https://github.com/MortenBeck)

---

**Last Updated**: 2026-12-13
**Version**: 2.0.0 (FastAPI)
**Migration**: Flask → FastAPI Complete ✅

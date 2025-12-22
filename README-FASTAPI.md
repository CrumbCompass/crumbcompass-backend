# CrumbCompass Backend (FastAPI)

FastAPI backend for the CrumbCompass bakery review system.

**Status**: 🚧 Migration in Progress

---

## 🎯 Migration Status

### ✅ Completed
- [x] Backend code extracted with git history (460 commits)
- [x] Migrations directory preserved
- [x] FastAPI project structure created
- [x] Core configuration files (config, database, security)
- [x] Main FastAPI application setup
- [x] API router structure

### ⏳ In Progress
- [ ] Create Supabase project
- [ ] Convert Marshmallow schemas → Pydantic (5 schemas)
- [ ] Migrate Flask blueprints → FastAPI routers (6 blueprints)
- [ ] Update service layer for async/await
- [ ] Convert tests to FastAPI TestClient

---

## 🏗️ Project Structure

```
crumbcompass-backend/
├── app/                        # FastAPI application
│   ├── __init__.py
│   ├── main.py                # FastAPI app entry point
│   ├── api/
│   │   ├── deps.py            # Common dependencies
│   │   └── v1/
│   │       ├── router.py      # Main API router
│   │       └── endpoints/     # API endpoints (to be created)
│   ├── core/
│   │   ├── config.py          # Settings with Pydantic
│   │   ├── database.py        # SQLAlchemy setup
│   │   └── security.py        # Supabase Auth
│   ├── models/                # SQLAlchemy models (from Flask)
│   ├── schemas/               # Pydantic schemas (to be created)
│   ├── services/              # Business logic (from Flask)
│   └── utils/                 # Utilities
│
├── migrations/                # Alembic migrations (preserved)
├── tests/                     # Test files (to be converted)
│
├── requirements-fastapi.txt   # FastAPI dependencies
├── .env.fastapi.example       # Environment template
└── README-FASTAPI.md          # This file
```

---

## 🚀 Quick Start

### Prerequisites
- Python 3.11+
- PostgreSQL (via Supabase)
- Virtual environment tool (venv, virtualenv, or conda)

### 1. Create Virtual Environment

```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

### 2. Install Dependencies

```bash
pip install -r requirements-fastapi.txt
```

### 3. Set Up Environment Variables

```bash
cp .env.fastapi.example .env
# Edit .env with your Supabase credentials
```

### 4. Set Up Supabase (If Not Done)

1. Go to [https://supabase.com](https://supabase.com)
2. Create new project: "crumbcompass"
3. Copy database URL from Settings → Database
4. Copy Auth credentials from Settings → API

### 5. Run Migrations

```bash
# Update alembic.ini to use new DATABASE_URL
alembic upgrade head
```

### 6. Run Development Server

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Or use the main.py directly:

```bash
python -m app.main
```

### 7. Access API Documentation

- **Swagger UI**: http://localhost:8000/api/v1/docs
- **ReDoc**: http://localhost:8000/api/v1/redoc
- **OpenAPI JSON**: http://localhost:8000/api/v1/openapi.json

---

## 📝 API Endpoints (Planned)

### Authentication
- `POST /api/v1/auth/register` - Register new user
- `POST /api/v1/auth/login` - Login user
- `POST /api/v1/auth/logout` - Logout user
- `GET /api/v1/auth/me` - Get current user

### Bakeries
- `GET /api/v1/bakeries` - List all bakeries (paginated)
- `GET /api/v1/bakeries/{id}` - Get bakery by ID
- `POST /api/v1/bakeries` - Create bakery (admin)
- `PATCH /api/v1/bakeries/{id}` - Update bakery (admin)
- `DELETE /api/v1/bakeries/{id}` - Delete bakery (admin)
- `GET /api/v1/bakeries/top` - Get top-rated bakeries
- `GET /api/v1/bakeries/search` - Search bakeries

### Products
- `GET /api/v1/products` - List all products
- `GET /api/v1/products/{id}` - Get product by ID
- `POST /api/v1/products` - Create product (admin)
- `PATCH /api/v1/products/{id}` - Update product (admin)
- `DELETE /api/v1/products/{id}` - Delete product (admin)

### Reviews
- `GET /api/v1/reviews/bakery/{id}` - Get bakery reviews
- `GET /api/v1/reviews/product/{id}` - Get product reviews
- `POST /api/v1/reviews/bakery` - Create bakery review (auth)
- `POST /api/v1/reviews/product` - Create product review (auth)
- `PATCH /api/v1/reviews/{id}` - Update review (owner)
- `DELETE /api/v1/reviews/{id}` - Delete review (owner)

### Categories
- `GET /api/v1/categories` - List all categories
- `GET /api/v1/categories/{id}` - Get category by ID
- `POST /api/v1/categories` - Create category (admin)

### Users
- `GET /api/v1/users/{id}` - Get user profile (auth)
- `PATCH /api/v1/users/{id}` - Update user profile (owner)
- `DELETE /api/v1/users/{id}` - Delete user account (owner)

---

## 🔧 Development

### Run Tests

```bash
pytest
```

### Run Tests with Coverage

```bash
pytest --cov=app --cov-report=html
```

### Code Formatting (Optional)

```bash
# Install ruff
pip install ruff

# Format code
ruff format .

# Check for issues
ruff check .
```

---

## 🗄️ Database

### Migrations

This project uses Alembic for database migrations.

#### Create a New Migration

```bash
alembic revision --autogenerate -m "Description of changes"
```

#### Apply Migrations

```bash
alembic upgrade head
```

#### Rollback Migration

```bash
alembic downgrade -1
```

### Database Models

SQLAlchemy models are located in `app/models/`:
- `bakery_models.py` - Bakery model
- `product_models.py` - Product model
- `review_models.py` - Review models (Bakery + Product reviews)
- `user_models.py` - User model
- `category_models.py` - Category model

---

## 🔐 Authentication

This project uses **Supabase Auth** for authentication:

- Email/password authentication
- Social logins (Google, Apple, Facebook)
- JWT token management
- User management
- GDPR-compliant

### Authentication Flow

1. User registers/logs in via frontend
2. Frontend sends credentials to `/api/v1/auth/login`
3. Backend validates with Supabase
4. Supabase returns access_token
5. Frontend stores token
6. Frontend sends token in Authorization header: `Bearer <token>`
7. Backend validates token with Supabase for protected endpoints

---

## 📦 Dependencies

### Core
- **FastAPI** - Modern, fast web framework
- **Uvicorn** - ASGI server
- **Pydantic** - Data validation using Python type annotations

### Database
- **SQLAlchemy** - ORM for database interactions
- **Alembic** - Database migration tool
- **psycopg2-binary** - PostgreSQL adapter

### Authentication
- **Supabase** - Backend-as-a-Service for auth and database

### Testing
- **pytest** - Testing framework
- **pytest-asyncio** - Async test support
- **httpx** - HTTP client for testing FastAPI

---

## 🌍 Environment Variables

| Variable | Description | Example |
|----------|-------------|---------|
| `DATABASE_URL` | PostgreSQL connection string | `postgresql://user:pass@host:5432/db` |
| `SUPABASE_URL` | Supabase project URL | `https://xxx.supabase.co` |
| `SUPABASE_KEY` | Supabase anon/public key | `eyJh...` |
| `BACKEND_CORS_ORIGINS` | Allowed frontend origins | `["http://localhost:5173"]` |
| `ENVIRONMENT` | Environment name | `development` / `production` |
| `SECRET_KEY` | Secret key for signing | Random secure string |

---

## 🚢 Deployment

### Railway (Recommended for MVP)

1. Push code to GitHub
2. Connect repository to Railway
3. Set environment variables in Railway dashboard
4. Railway auto-deploys on push to main

### AWS (Future)

Planned migration to AWS for production:
- **EC2** or **ECS** for application
- **RDS** for PostgreSQL (or keep Supabase)
- **CloudFront** for CDN
- **Route 53** for DNS

---

## 📚 Resources

- [FastAPI Documentation](https://fastapi.tiangolo.com/)
- [Pydantic Documentation](https://docs.pydantic.dev/)
- [SQLAlchemy 2.0 Documentation](https://docs.sqlalchemy.org/en/20/)
- [Supabase Documentation](https://supabase.com/docs)
- [Alembic Documentation](https://alembic.sqlalchemy.org/)

---

## 🤝 Contributing

This is a student project for DTU. Team members:
- You (MortenBeck) - Lead developer
- 3 collaborators (to be added)

### Development Workflow

1. Create feature branch from `main`
2. Make changes
3. Write/update tests
4. Commit with descriptive message
5. Push and create pull request
6. Wait for review
7. Merge to main

---

## 📝 License

This project is for educational purposes as part of DTU coursework.

---

## 🔗 Related Repositories

- **Frontend**: [crumbcompass-web](https://github.com/MortenBeck/crumbcompass-web)
- **iOS**: [crumbcompass-ios](https://github.com/MortenBeck/crumbcompass-ios)
- **Android**: [crumbcompass-android](https://github.com/MortenBeck/crumbcompass-android)

---

## 📧 Contact

- **Email**: s224572@dtu.dk
- **GitHub**: [@MortenBeck](https://github.com/MortenBeck)

---

**Last Updated**: 2025-12-22
**Version**: 2.0.0 (FastAPI Migration)

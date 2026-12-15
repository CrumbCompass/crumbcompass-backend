"""
FastAPI Configuration using Pydantic Settings
"""
from typing import List
from functools import lru_cache
from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables"""

    # Project Info
    PROJECT_NAME: str = "CrumbCompass API"
    VERSION: str = "2.0.0"
    API_V1_STR: str = "/api/v1"
    ENVIRONMENT: str = "development"

    # Database Configuration
    # Example: postgresql://postgres:password@db.supabase.co:5432/postgres
    DATABASE_URL: str = "sqlite:///./test.db"  # Default for development

    # Supabase Authentication
    # Get these from Supabase Dashboard -> Settings -> API Keys
    SUPABASE_URL: str = ""
    # Publishable key (sb_publishable_...). Legacy JWT keys (eyJ...) are disabled
    # on the project and refused at startup.
    SUPABASE_KEY: str = ""
    # Secret key (sb_secret_...), server-side only. Not used yet; admin user
    # creation (STATUS task C-1) will need it.
    SUPABASE_SECRET_KEY: str = ""
    # Where Supabase's password reset email sends the user (a page on the web client).
    # Must also be listed under Supabase Dashboard -> Auth -> URL Configuration -> Redirect URLs.
    PASSWORD_RESET_REDIRECT_URL: str = ""

    @field_validator("SUPABASE_KEY", "SUPABASE_SECRET_KEY")
    @classmethod
    def _no_legacy_supabase_keys(cls, value: str, info) -> str:
        """Refuse legacy keys and keys in the wrong slot, with a clear message at startup."""
        if not value:
            return value
        expected = "sb_publishable_" if info.field_name == "SUPABASE_KEY" else "sb_secret_"
        if value.startswith("eyJ"):
            raise ValueError(
                f"{info.field_name} is a legacy JWT key, which is disabled on the project. "
                f"Use the {expected}... key from Supabase Dashboard -> Settings -> API Keys."
            )
        if not value.startswith(expected):
            raise ValueError(f"{info.field_name} must start with {expected}")
        return value

    # AI features (STATUS A-2 moderation, A-3 summaries), via the Anthropic API.
    # Both default to Claude Haiku 5.5: the work is simple and it is the cheapest
    # model (decided by Morten, 2026-12-14).
    # Neither runs on a user's request (A-5, Morten 2026-12-15): reviews publish
    # after the local filter, an hourly job has AI check the new ones, and a daily
    # job rebuilds summaries through the Message Batches API. The jobs are
    # triggered by .github/workflows/ai-jobs.yml calling /api/v1/ai/jobs/*.
    # Server-side only. Empty = AI off: reviews only get the local filter and no
    # summaries are generated.
    ANTHROPIC_API_KEY: str = ""
    # Shared secret the scheduler sends in the X-Job-Token header to run the AI
    # jobs. Empty = only a logged-in admin can run them.
    AI_JOBS_TOKEN: str = ""
    # Reviews judged per moderation request, and at most this many per hourly run.
    AI_MODERATION_CHUNK_SIZE: int = 25
    AI_MODERATION_MAX_PER_RUN: int = 500
    # Extra words the local filter holds a review for (comma-separated, any case).
    MODERATION_BLOCKLIST: str = ""
    AI_MODERATION_MODEL: str = "claude-haiku-5-5"
    AI_SUMMARY_MODEL: str = "claude-haiku-5-5"
    # A bakery or product needs this many approved reviews before it gets a summary.
    AI_SUMMARY_MIN_REVIEWS: int = 3
    # Newest approved reviews sent to the model per summary.
    AI_SUMMARY_MAX_REVIEWS: int = 150

    # CORS Configuration
    # Add frontend URLs that should be allowed to access the API
    BACKEND_CORS_ORIGINS: List[str] = [
        "http://localhost:5173",  # Vite dev server
        "http://localhost:3000",  # Alternative dev port
    ]

    # Security
    SECRET_KEY: str = "change-this-in-production-use-secrets-manager"  # noqa: S105 - placeholder, unused

    # Caching Configuration
    # Redis URL for caching (optional - falls back to in-memory if not provided)
    # Example: redis://localhost:6379/0 or redis://user:password@host:port/db
    REDIS_URL: str = ""
    CACHE_DEFAULT_TTL: int = 300  # Default cache TTL in seconds (5 minutes)

    @model_validator(mode="after")
    def _production_needs_real_services(self):
        """Refuse to start production half-configured (e.g. a Render secret not pasted yet).

        Without this, a missing DATABASE_URL silently falls back to a local SQLite file.
        """
        if self.ENVIRONMENT != "production":
            return self
        missing = [
            name
            for name in ("DATABASE_URL", "SUPABASE_URL", "SUPABASE_KEY", "SUPABASE_SECRET_KEY")
            if not getattr(self, name)
        ]
        if missing:
            raise ValueError(f"ENVIRONMENT=production but these are not set: {', '.join(missing)}")
        if not self.DATABASE_URL.startswith("postgresql"):
            raise ValueError("ENVIRONMENT=production needs a postgresql:// DATABASE_URL")
        return self

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore"
    )


@lru_cache()
def get_settings() -> Settings:
    """
    Create and cache settings instance.
    Using lru_cache ensures settings are loaded only once.
    """
    return Settings()


# Export settings instance
settings = get_settings()

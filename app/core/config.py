"""
FastAPI Configuration using Pydantic Settings
"""
from typing import List
from functools import lru_cache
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
    # Get these from Supabase Dashboard -> Settings -> API
    SUPABASE_URL: str = ""
    SUPABASE_KEY: str = ""
    # Where Supabase's password reset email sends the user (a page on the web client).
    # Must also be listed under Supabase Dashboard -> Auth -> URL Configuration -> Redirect URLs.
    PASSWORD_RESET_REDIRECT_URL: str = ""

    # CORS Configuration
    # Add frontend URLs that should be allowed to access the API
    BACKEND_CORS_ORIGINS: List[str] = [
        "http://localhost:5173",  # Vite dev server
        "http://localhost:3000",  # Alternative dev port
    ]

    # Security
    SECRET_KEY: str = "change-this-in-production-use-secrets-manager"

    # Caching Configuration
    # Redis URL for caching (optional - falls back to in-memory if not provided)
    # Example: redis://localhost:6379/0 or redis://user:password@host:port/db
    REDIS_URL: str = ""
    CACHE_DEFAULT_TTL: int = 300  # Default cache TTL in seconds (5 minutes)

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

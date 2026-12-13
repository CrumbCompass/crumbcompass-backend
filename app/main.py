"""
CrumbCompass FastAPI Application

Main application entry point for the CrumbCompass bakery review system.
"""
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
import time

from app.core.config import settings
from app.api.v1.router import api_router
from app.utils.logging import app_logger, log_request


# Create FastAPI application instance
app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description="FastAPI backend for CrumbCompass bakery review system",
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    docs_url=f"{settings.API_V1_STR}/docs",
    redoc_url=f"{settings.API_V1_STR}/redoc",
)


# ============================================================
# Middleware Configuration
# ============================================================

# Request logging middleware
@app.middleware("http")
async def log_requests(request: Request, call_next):
    """Log all HTTP requests with timing"""
    start_time = time.time()

    # Process request
    response = await call_next(request)

    # Calculate duration
    duration_ms = (time.time() - start_time) * 1000

    # Log request
    log_request(
        app_logger,
        method=request.method,
        path=request.url.path,
        status_code=response.status_code,
        duration_ms=duration_ms
    )

    return response


# Configure CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.BACKEND_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],  # Allows all HTTP methods
    allow_headers=["*"],  # Allows all headers
)


# Include API router with /api/v1 prefix
app.include_router(api_router, prefix=settings.API_V1_STR)


@app.get("/", tags=["root"])
def root():
    """
    Root endpoint - Basic API information
    """
    return {
        "message": "CrumbCompass API",
        "version": settings.VERSION,
        "docs": f"{settings.API_V1_STR}/docs",
    }


@app.get("/health", tags=["health"])
def health_check():
    """
    Health check endpoint for monitoring and load balancers
    """
    return {
        "status": "healthy",
        "environment": settings.ENVIRONMENT,
        "version": settings.VERSION,
    }


# ============================================================
# Startup and Shutdown Events
# ============================================================

@app.on_event("startup")
async def startup_event():
    """
    Actions to perform when application starts
    """
    app_logger.info(f"🚀 {settings.PROJECT_NAME} v{settings.VERSION} starting...")
    app_logger.info(f"📝 API Documentation: {settings.API_V1_STR}/docs")
    app_logger.info(f"🌍 Environment: {settings.ENVIRONMENT}")

    # Initialize caching
    from app.utils.caching import get_cache_status
    cache_status = get_cache_status()
    app_logger.info(f"💾 Cache backend: {cache_status['backend']}")
    if cache_status['connected']:
        app_logger.info(f"✅ Redis connected: {cache_status['redis_url']}")
    else:
        app_logger.warning("⚠️  Using in-memory cache (Redis not configured)")

    # TODO: Initialize Supabase client when credentials are provided
    # from app.core.security import auth_client
    # auth_client.initialize_client()


@app.on_event("shutdown")
async def shutdown_event():
    """
    Actions to perform when application shuts down
    """
    app_logger.info(f"👋 {settings.PROJECT_NAME} shutting down...")


if __name__ == "__main__":
    # For development only - use uvicorn command in production
    import uvicorn

    uvicorn.run(
        "app.main:app",
        # Local dev entry point only; production runs scripts/start.sh.
        host="0.0.0.0",  # noqa: S104  # nosec B104
        port=8000,
        reload=True,  # Auto-reload on code changes
        log_level="info",
    )

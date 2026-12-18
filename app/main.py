"""
CrumbCompass FastAPI Application

Main application entry point for the CrumbCompass bakery review system.
"""
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import time

from app.core.config import settings
from app.core.monitoring import init_error_reporting
from app.core.rate_limit import client_ip, current_client_ip, enforce
from app.api.v1.router import api_router
from app.utils.logging import app_logger, log_request


# Before the app exists, so the SDK hooks into FastAPI and Starlette.
init_error_reporting()

# Create FastAPI application instance
app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description="FastAPI backend for the CRUMB. COMPASS bakery review site",
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    docs_url=f"{settings.API_V1_STR}/docs",
    redoc_url=f"{settings.API_V1_STR}/redoc",
)


# ============================================================
# Middleware Configuration
# ============================================================

# Rate limiting (app/core/rate_limit.py): every /api request counts against
# RATE_LIMIT_DEFAULT per client IP. Added before the logging middleware, so it
# runs inside it (429s are logged) and inside CORS (browsers can read the 429).
@app.middleware("http")
async def rate_limit_requests(request: Request, call_next):
    ip = client_ip(request)
    current_client_ip.set(ip)  # Supabase Auth calls forward it (Sb-Forwarded-For)
    if request.url.path.startswith("/api/") and request.method != "OPTIONS":
        try:
            enforce("default", f"ip:{ip}", "RATE_LIMIT_DEFAULT")
        except HTTPException as exc:
            return JSONResponse({"detail": exc.detail}, status_code=exc.status_code, headers=exc.headers)
    return await call_next(request)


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
        "message": "CRUMB. COMPASS API",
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

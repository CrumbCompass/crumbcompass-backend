"""
CrumbCompass FastAPI Application

Main application entry point for the CrumbCompass bakery review system.
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.api.v1.router import api_router


# Create FastAPI application instance
app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description="FastAPI backend for CrumbCompass bakery review system",
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    docs_url=f"{settings.API_V1_STR}/docs",
    redoc_url=f"{settings.API_V1_STR}/redoc",
)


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


# Optional: Startup and shutdown events
@app.on_event("startup")
async def startup_event():
    """
    Actions to perform when application starts
    """
    print(f"🚀 {settings.PROJECT_NAME} v{settings.VERSION} starting...")
    print(f"📝 API Documentation: {settings.API_V1_STR}/docs")
    print(f"🌍 Environment: {settings.ENVIRONMENT}")

    # TODO: Initialize Supabase client when credentials are provided
    # from app.core.security import auth_client
    # auth_client.initialize_client()


@app.on_event("shutdown")
async def shutdown_event():
    """
    Actions to perform when application shuts down
    """
    print(f"👋 {settings.PROJECT_NAME} shutting down...")


if __name__ == "__main__":
    # For development only - use uvicorn command in production
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,  # Auto-reload on code changes
        log_level="info",
    )

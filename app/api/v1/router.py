"""
API v1 Router

Main router that includes all endpoint routers for API version 1.
"""
from fastapi import APIRouter

# Import endpoint routers as they are created
from app.api.v1.endpoints import ai, bakeries, products, reviews, categories, users, auth


# Create main API router
api_router = APIRouter()


# Include routers as endpoints are migrated
api_router.include_router(bakeries.router, prefix="/bakeries", tags=["bakeries"])
api_router.include_router(products.router, prefix="/products", tags=["products"])
api_router.include_router(reviews.router, prefix="/reviews", tags=["reviews"])
api_router.include_router(categories.router, prefix="/categories", tags=["categories"])
api_router.include_router(users.router, prefix="/users", tags=["users"])
api_router.include_router(auth.router, prefix="/auth", tags=["authentication"])
api_router.include_router(ai.router, prefix="/ai", tags=["ai"])

# All routers migrated! ✅


# Temporary: Health check endpoint in API v1
@api_router.get("/", tags=["root"])
def api_root():
    """API v1 root endpoint"""
    return {
        "message": "CRUMB. COMPASS API v1",
        "status": "active",
        "endpoints": {
            "docs": "/api/v1/docs",
            "redoc": "/api/v1/redoc",
            "openapi": "/api/v1/openapi.json",
        },
    }

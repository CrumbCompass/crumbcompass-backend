"""
Bakery endpoints for CrumbCompass API
"""
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.api.deps import get_db
from app.core.security import get_current_admin_user
from app.schemas.bakery import BakeryCreate, BakeryUpdate, BakeryResponse
from app.models.bakery_models import Bakery
from app.models.review_models import BakeryReview
from app.models.user_models import User

router = APIRouter()


@router.get("/top", response_model=List[BakeryResponse])
def get_top_rated_bakeries(
    limit: int = Query(4, ge=1, le=20, description="Number of top bakeries to return"),
    db: Session = Depends(get_db),
):
    """
    Get top-rated bakeries sorted by average rating

    Returns bakeries sorted by their average overall rating (highest first).
    Only includes bakeries that have at least one review.

    - **limit**: Maximum number of bakeries to return (default: 4, max: 20)
    """
    # Subquery to calculate average ratings for each bakery
    avg_ratings = (
        db.query(
            BakeryReview.bakery_id,
            func.avg(BakeryReview.overall_rating).label("avg_rating"),
            func.count(BakeryReview.id).label("review_count"),
        )
        .group_by(BakeryReview.bakery_id)
        .subquery()
    )

    # Join bakeries with their average ratings and sort
    top_bakeries = (
        db.query(Bakery)
        .join(avg_ratings, Bakery.id == avg_ratings.c.bakery_id)
        .order_by(avg_ratings.c.avg_rating.desc())
        .limit(limit)
        .all()
    )

    # Enhance with detailed stats
    for bakery in top_bakeries:
        stats = _get_bakery_stats(db, bakery.id)
        bakery.average_rating = stats.get("average_rating", 0)
        bakery.review_count = stats.get("review_count", 0)

    return top_bakeries


@router.get("/", response_model=List[BakeryResponse])
def get_bakeries(
    skip: int = Query(0, ge=0, description="Number of bakeries to skip"),
    limit: int = Query(100, ge=1, le=100, description="Max number of bakeries to return"),
    zip_code: Optional[str] = Query(None, description="Filter by zip code"),
    search: Optional[str] = Query(None, description="Search bakeries by name"),
    db: Session = Depends(get_db),
):
    """
    Get all bakeries with optional filtering and pagination

    - **skip**: Number of records to skip (for pagination)
    - **limit**: Maximum number of records to return (max 100)
    - **zip_code**: Filter by 4-digit zip code
    - **search**: Case-insensitive search by bakery name
    """
    query = db.query(Bakery)

    # Apply filters
    if zip_code:
        query = query.filter(Bakery.zip_code == zip_code)

    if search:
        query = query.filter(Bakery.name.ilike(f"%{search}%"))

    # Order by name and apply pagination
    bakeries = query.order_by(Bakery.name).offset(skip).limit(limit).all()

    # Enhance bakeries with rating information
    for bakery in bakeries:
        stats = _get_bakery_stats(db, bakery.id)
        bakery.average_rating = stats.get("average_rating", 0)
        bakery.review_count = stats.get("review_count", 0)

    return bakeries


@router.get("/stats")
def get_bulk_bakery_stats(
    ids: str = Query(..., description="Comma-separated bakery IDs (e.g., '1,2,3')"),
    db: Session = Depends(get_db),
):
    """
    Get stats for multiple bakeries in a single request

    Efficient bulk fetching of bakery statistics. Returns detailed stats
    including average ratings, review counts, and individual rating breakdowns
    for service, price, atmosphere, and location.

    - **ids**: Comma-separated list of bakery IDs (max: 50)

    Example: `/bakeries/stats?ids=1,2,3,4,5`
    """
    # Parse and validate IDs
    try:
        id_list = [int(i.strip()) for i in ids.split(",") if i.strip().isdigit()]
    except ValueError:
        raise HTTPException(
            status_code=400, detail="IDs must be a comma-separated list of integers"
        )

    if not id_list:
        raise HTTPException(status_code=400, detail="No valid IDs provided")

    if len(id_list) > 50:
        raise HTTPException(
            status_code=400, detail="Maximum 50 bakery IDs allowed per request"
        )

    # Fetch stats for each bakery
    stats_list = []
    for bakery_id in id_list:
        try:
            # Check if bakery exists
            bakery = db.query(Bakery).filter(Bakery.id == bakery_id).first()
            if not bakery:
                continue  # Skip non-existent bakeries

            stats = _get_bakery_stats(db, bakery_id)
            stats_list.append({"bakery_id": bakery_id, **stats})
        except Exception:
            # Log error but continue processing other bakeries
            continue

    return {"stats": stats_list}


@router.get("/{bakery_id}/stats")
def get_bakery_stats_endpoint(
    bakery_id: int,
    db: Session = Depends(get_db),
):
    """
    Get detailed statistics for a specific bakery

    Returns comprehensive statistics including:
    - Overall average rating
    - Total review count
    - Detailed rating breakdowns:
      - Overall rating
      - Service rating
      - Price rating
      - Atmosphere rating
      - Location rating

    Each rating is calculated from all reviews that include that specific rating.
    """
    # Check if bakery exists
    bakery = db.query(Bakery).filter(Bakery.id == bakery_id).first()
    if not bakery:
        raise HTTPException(status_code=404, detail="Bakery not found")

    return _get_bakery_stats(db, bakery_id)


@router.get("/{bakery_id}/products")
def get_bakery_products(
    bakery_id: int,
    db: Session = Depends(get_db),
):
    """
    Get all products for a specific bakery

    Returns a list of all products associated with the given bakery.
    Useful for displaying a bakery's product catalog.
    """
    from app.models.product_models import Product

    # Check if bakery exists
    bakery = db.query(Bakery).filter(Bakery.id == bakery_id).first()
    if not bakery:
        raise HTTPException(status_code=404, detail="Bakery not found")

    # Fetch all products for this bakery
    products = (
        db.query(Product)
        .filter(Product.bakery_id == bakery_id)
        .order_by(Product.name)
        .all()
    )

    return {"products": products}


@router.get("/{bakery_id}", response_model=BakeryResponse)
def get_bakery(
    bakery_id: int,
    db: Session = Depends(get_db),
):
    """
    Get a specific bakery by ID

    Returns bakery details including:
    - Basic information (name, address, etc.)
    - Average rating and review count
    """
    bakery = db.query(Bakery).filter(Bakery.id == bakery_id).first()

    if not bakery:
        raise HTTPException(status_code=404, detail="Bakery not found")

    # Add rating information
    stats = _get_bakery_stats(db, bakery_id)
    bakery.average_rating = stats.get("average_rating", 0)
    bakery.review_count = stats.get("review_count", 0)

    return bakery


@router.post("/", response_model=BakeryResponse, status_code=201)
async def create_bakery(
    bakery_data: BakeryCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_admin_user),
):
    """
    Create a new bakery (admin only)

    Requires authentication and admin privileges.
    Only users with is_admin=True can create bakeries.

    Authentication: Bearer token required in Authorization header.
    """
    # Create new bakery instance
    # Map camelCase fields to snake_case for database
    bakery = Bakery(
        name=bakery_data.name,
        zip_code=bakery_data.zipCode,
        street_name=bakery_data.streetName,
        street_number=bakery_data.streetNumber,
        image_url=bakery_data.imageUrl,
        website_url=bakery_data.websiteUrl,
    )

    db.add(bakery)
    db.commit()
    db.refresh(bakery)

    return bakery


@router.patch("/{bakery_id}", response_model=BakeryResponse)
async def update_bakery(
    bakery_id: int,
    bakery_data: BakeryUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_admin_user),
):
    """
    Update a bakery (admin only)

    Requires authentication and admin privileges.
    Only users with is_admin=True can update bakeries.
    Supports partial updates - only provided fields will be updated.

    Authentication: Bearer token required in Authorization header.
    """
    bakery = db.query(Bakery).filter(Bakery.id == bakery_id).first()

    if not bakery:
        raise HTTPException(status_code=404, detail="Bakery not found")

    # Update only provided fields
    update_data = bakery_data.model_dump(exclude_unset=True)

    # Map camelCase to snake_case
    field_mapping = {
        "name": "name",
        "zipCode": "zip_code",
        "streetName": "street_name",
        "streetNumber": "street_number",
        "imageUrl": "image_url",
        "websiteUrl": "website_url",
    }

    for field_name, value in update_data.items():
        db_field = field_mapping.get(field_name, field_name)
        setattr(bakery, db_field, value)

    db.commit()
    db.refresh(bakery)

    return bakery


@router.delete("/{bakery_id}", status_code=204)
async def delete_bakery(
    bakery_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_admin_user),
):
    """
    Delete a bakery (admin only)

    Requires authentication and admin privileges.
    Only users with is_admin=True can delete bakeries.
    Cascade deletes all associated products and reviews.

    Authentication: Bearer token required in Authorization header.
    """
    bakery = db.query(Bakery).filter(Bakery.id == bakery_id).first()

    if not bakery:
        raise HTTPException(status_code=404, detail="Bakery not found")

    db.delete(bakery)
    db.commit()

    return None


# ============================================================
# Backwards Compatibility Aliases
# ============================================================


@router.post("/create", response_model=BakeryResponse, status_code=201, include_in_schema=False)
async def create_bakery_legacy(
    bakery_data: BakeryCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_admin_user),
):
    """
    Legacy endpoint for backwards compatibility
    Redirects to POST /bakeries/
    """
    return await create_bakery(bakery_data, db, current_user)


@router.patch("/update/{bakery_id}", response_model=BakeryResponse, include_in_schema=False)
async def update_bakery_legacy(
    bakery_id: int,
    bakery_data: BakeryUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_admin_user),
):
    """
    Legacy endpoint for backwards compatibility
    Redirects to PATCH /bakeries/{bakery_id}
    """
    return await update_bakery(bakery_id, bakery_data, db, current_user)


@router.delete("/delete/{bakery_id}", status_code=204, include_in_schema=False)
async def delete_bakery_legacy(
    bakery_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_admin_user),
):
    """
    Legacy endpoint for backwards compatibility
    Redirects to DELETE /bakeries/{bakery_id}
    """
    return await delete_bakery(bakery_id, db, current_user)


@router.get("/search", response_model=List[BakeryResponse], include_in_schema=False)
def search_bakeries_legacy(
    q: str = Query(..., min_length=2, description="Search term"),
    db: Session = Depends(get_db),
):
    """
    Legacy endpoint for backwards compatibility
    Flask uses /bakeries/search?q=term
    Redirects to GET /bakeries/?search=term
    """
    return get_bakeries(skip=0, limit=100, zip_code=None, search=q, db=db)


# ============================================================
# Helper Functions
# ============================================================

def _get_bakery_stats(db: Session, bakery_id: int) -> dict:
    """
    Calculate bakery statistics including average ratings

    Returns:
        dict with average_rating, review_count, and individual rating averages
    """
    reviews = db.query(BakeryReview).filter(BakeryReview.bakery_id == bakery_id).all()

    if not reviews:
        return {
            "average_rating": 0,
            "review_count": 0,
            "ratings": {
                "overall": 0,
                "service": 0,
                "price": 0,
                "atmosphere": 0,
                "location": 0,
            },
        }

    # Calculate averages
    total_reviews = len(reviews)

    overall_sum = sum(r.overall_rating for r in reviews)
    service_sum = sum(r.service_rating for r in reviews if r.service_rating)
    price_sum = sum(r.price_rating for r in reviews if r.price_rating)
    atmosphere_sum = sum(r.atmosphere_rating for r in reviews if r.atmosphere_rating)
    location_sum = sum(r.location_rating for r in reviews if r.location_rating)

    service_count = sum(1 for r in reviews if r.service_rating)
    price_count = sum(1 for r in reviews if r.price_rating)
    atmosphere_count = sum(1 for r in reviews if r.atmosphere_rating)
    location_count = sum(1 for r in reviews if r.location_rating)

    return {
        "average_rating": round(overall_sum / total_reviews, 1) if total_reviews else 0,
        "review_count": total_reviews,
        "ratings": {
            "overall": round(overall_sum / total_reviews, 1) if total_reviews else 0,
            "service": round(service_sum / service_count, 1) if service_count else 0,
            "price": round(price_sum / price_count, 1) if price_count else 0,
            "atmosphere": round(atmosphere_sum / atmosphere_count, 1) if atmosphere_count else 0,
            "location": round(location_sum / location_count, 1) if location_count else 0,
        },
    }

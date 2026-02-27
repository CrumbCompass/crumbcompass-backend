"""
Product endpoints for CrumbCompass API
"""
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.api.deps import get_db
from app.schemas.product import ProductCreate, ProductUpdate, ProductResponse
from app.models.product_models import Product
from app.models.bakery_models import Bakery
from app.models.category_models import Subcategory
from app.models.review_models import ProductReview
from app.models.user_models import User
from app.core.security import get_current_admin_user
from app.utils.caching import cache_endpoint

router = APIRouter()


@router.get("/top", response_model=List[ProductResponse])
def get_top_rated_products(
    limit: int = Query(5, ge=1, le=20, description="Number of top products to return"),
    db: Session = Depends(get_db),
):
    """
    Get top-rated products sorted by average rating

    Returns products sorted by their average overall rating (highest first).
    Only includes products that have at least one review.

    - **limit**: Maximum number of products to return (default: 5, max: 20)
    """
    # Subquery to calculate average ratings for each product
    avg_ratings = (
        db.query(
            ProductReview.product_id,
            func.avg(ProductReview.overall_rating).label("avg_rating"),
            func.count(ProductReview.id).label("review_count"),
        )
        .group_by(ProductReview.product_id)
        .subquery()
    )

    # Join products with their average ratings and sort
    top_products = (
        db.query(Product)
        .join(avg_ratings, Product.id == avg_ratings.c.product_id)
        .order_by(avg_ratings.c.avg_rating.desc())
        .limit(limit)
        .all()
    )

    # Enhance with detailed stats
    for product in top_products:
        stats = _get_product_stats(db, product.id)
        product.average_rating = stats.get("average_rating", 0.0)
        product.review_count = stats.get("review_count", 0)

    return top_products


@router.get("/", response_model=List[ProductResponse])
def get_products(
    skip: int = Query(0, ge=0, description="Number of products to skip"),
    limit: int = Query(100, ge=1, le=100, description="Max number of products to return"),
    db: Session = Depends(get_db),
):
    """
    Get all products with pagination

    - **skip**: Number of records to skip (for pagination)
    - **limit**: Maximum number of records to return (max 100)
    """
    products = db.query(Product).order_by(Product.name).offset(skip).limit(limit).all()

    # Enhance products with rating information
    for product in products:
        stats = _get_product_stats(db, product.id)
        product.average_rating = stats.get("average_rating", 0.0)
        product.review_count = stats.get("review_count", 0)

    return products


@router.get("/{product_id}", response_model=ProductResponse)
def get_product(
    product_id: int,
    db: Session = Depends(get_db),
):
    """
    Get a specific product by ID

    Returns product details including:
    - Basic information (name, bakery, category, etc.)
    - Average rating and review count
    """
    product = db.query(Product).filter(Product.id == product_id).first()

    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    # Add rating information
    stats = _get_product_stats(db, product_id)
    product.average_rating = stats.get("average_rating", 0.0)
    product.review_count = stats.get("review_count", 0)

    return product


@router.get("/{product_id}/stats")
def get_product_stats(
    product_id: int,
    db: Session = Depends(get_db),
):
    """
    Get statistics for a product including review averages

    Returns detailed stats:
    - average_rating: Overall average rating
    - review_count: Total number of reviews
    """
    # Check if product exists
    product = db.query(Product).filter(Product.id == product_id).first()

    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    stats = _get_product_stats(db, product_id)
    return stats


@router.get("/bakery/{bakery_id}", response_model=List[ProductResponse])
def get_products_by_bakery(
    bakery_id: int,
    db: Session = Depends(get_db),
):
    """
    Get all products for a specific bakery

    Returns all products belonging to the specified bakery,
    ordered by name.
    """
    products = (
        db.query(Product)
        .filter(Product.bakery_id == bakery_id)
        .order_by(Product.name)
        .all()
    )

    # Enhance products with rating information
    for product in products:
        stats = _get_product_stats(db, product.id)
        product.average_rating = stats.get("average_rating", 0.0)
        product.review_count = stats.get("review_count", 0)

    return products


@router.get("/category/{category_id}", response_model=List[ProductResponse])
def get_products_by_category(
    category_id: int,
    db: Session = Depends(get_db),
):
    """
    Get all products for a specific category

    Returns all products belonging to the specified category,
    ordered by name.
    """
    products = (
        db.query(Product)
        .filter(Product.category_id == category_id)
        .order_by(Product.name)
        .all()
    )

    # Enhance products with rating information
    for product in products:
        stats = _get_product_stats(db, product.id)
        product.average_rating = stats.get("average_rating", 0.0)
        product.review_count = stats.get("review_count", 0)

    return products


@router.get("/subcategory/{subcategory_id}", response_model=List[ProductResponse])
@cache_endpoint(ttl=60)
async def get_products_by_subcategory(
    subcategory_id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Get all products for a specific subcategory by ID

    Returns all products belonging to the specified subcategory,
    ordered by name.

    Cached for 60 seconds for better performance.
    """
    # Check if subcategory exists
    subcategory = db.query(Subcategory).filter(Subcategory.id == subcategory_id).first()

    if not subcategory:
        raise HTTPException(status_code=404, detail="Subcategory not found")

    products = (
        db.query(Product)
        .filter(Product.subcategory_id == subcategory_id)
        .order_by(Product.name)
        .all()
    )

    # Enhance products with rating information
    for product in products:
        stats = _get_product_stats(db, product.id)
        product.average_rating = stats.get("average_rating", 0.0)
        product.review_count = stats.get("review_count", 0)

    return products


@router.get("/search/", response_model=List[ProductResponse])
def search_products(
    q: str = Query(..., min_length=2, description="Search term (minimum 2 characters)"),
    db: Session = Depends(get_db),
):
    """
    Search products by name

    - **q**: Search term (case-insensitive, minimum 2 characters)

    Returns all products matching the search term in their name.
    """
    products = (
        db.query(Product)
        .filter(Product.name.ilike(f"%{q}%"))
        .order_by(Product.name)
        .all()
    )

    # Enhance products with rating information
    for product in products:
        stats = _get_product_stats(db, product.id)
        product.average_rating = stats.get("average_rating", 0.0)
        product.review_count = stats.get("review_count", 0)

    return products


@router.post("/", response_model=ProductResponse, status_code=status.HTTP_201_CREATED)
async def create_product(
    product_data: ProductCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    """
    Create a new product (admin only)

    Requires authentication and admin privileges.

    Validation rules:
    - name and bakeryId are required
    - If subcategoryId is provided, categoryId must also be provided
    - Subcategory must belong to the selected category

    Authentication: Bearer token required with admin privileges.
    """
    # Check if bakery exists
    bakery = db.query(Bakery).filter(Bakery.id == product_data.bakeryId).first()
    if not bakery:
        raise HTTPException(status_code=404, detail="Bakery not found")

    # Validate subcategory-category relationship
    if product_data.subcategoryId and not product_data.categoryId:
        raise HTTPException(
            status_code=400,
            detail="Category is required when subcategory is provided"
        )

    # If both category and subcategory are provided, check relationship
    if product_data.subcategoryId and product_data.categoryId:
        subcategory = db.query(Subcategory).filter(
            Subcategory.id == product_data.subcategoryId
        ).first()

        if not subcategory:
            raise HTTPException(status_code=404, detail="Subcategory not found")

        if subcategory.category_id != product_data.categoryId:
            raise HTTPException(
                status_code=400,
                detail="Subcategory does not belong to the selected category"
            )

    # Create new product instance
    # Map camelCase fields to snake_case for database
    product = Product(
        name=product_data.name,
        bakery_id=product_data.bakeryId,
        category_id=product_data.categoryId,
        subcategory_id=product_data.subcategoryId,
        image_url=product_data.imageUrl,
    )

    db.add(product)
    db.commit()
    db.refresh(product)

    return product


@router.patch("/{product_id}", response_model=ProductResponse)
async def update_product(
    product_id: int,
    product_data: ProductUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    """
    Update a product (admin only)

    Requires authentication and admin privileges.
    Supports partial updates - only provided fields will be updated.

    Authentication: Bearer token required with admin privileges.
    """
    product = db.query(Product).filter(Product.id == product_id).first()

    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    # Update only provided fields
    update_data = product_data.model_dump(exclude_unset=True)

    # Validate bakery if being updated
    if "bakeryId" in update_data:
        bakery = db.query(Bakery).filter(Bakery.id == update_data["bakeryId"]).first()
        if not bakery:
            raise HTTPException(status_code=404, detail="Bakery not found")

    # Validate subcategory-category relationship if updating
    if "subcategoryId" in update_data:
        if update_data["subcategoryId"] is not None:
            # If subcategoryId is provided, categoryId must also be provided (or already set)
            category_id = update_data.get("categoryId", product.category_id)
            if not category_id:
                raise HTTPException(
                    status_code=400,
                    detail="Category is required when subcategory is provided"
                )

            # Verify subcategory exists and belongs to category
            subcategory = db.query(Subcategory).filter(
                Subcategory.id == update_data["subcategoryId"]
            ).first()

            if not subcategory:
                raise HTTPException(status_code=404, detail="Subcategory not found")

            if subcategory.category_id != category_id:
                raise HTTPException(
                    status_code=400,
                    detail="Subcategory does not belong to the selected category"
                )

    # Map camelCase to snake_case and update fields
    field_mapping = {
        "name": "name",
        "bakeryId": "bakery_id",
        "categoryId": "category_id",
        "subcategoryId": "subcategory_id",
        "imageUrl": "image_url",
    }

    for field_name, value in update_data.items():
        db_field = field_mapping.get(field_name, field_name)
        setattr(product, db_field, value)

    db.commit()
    db.refresh(product)

    return product


@router.delete("/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_product(
    product_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    """
    Delete a product (admin only)

    Requires authentication and admin privileges.
    Cascade deletes all associated reviews.

    Authentication: Bearer token required with admin privileges.
    """
    product = db.query(Product).filter(Product.id == product_id).first()

    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    db.delete(product)
    db.commit()

    return None


# ============================================================
# Backwards Compatibility Aliases
# ============================================================


@router.post("/create", response_model=ProductResponse, status_code=status.HTTP_201_CREATED, include_in_schema=False)
async def create_product_legacy(
    product_data: ProductCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    """
    Legacy endpoint for backwards compatibility
    Redirects to POST /products/
    """
    return await create_product(product_data, db, admin)


@router.patch("/update/{product_id}", response_model=ProductResponse, include_in_schema=False)
async def update_product_legacy(
    product_id: int,
    product_data: ProductUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    """
    Legacy endpoint for backwards compatibility
    Redirects to PATCH /products/{product_id}
    """
    return await update_product(product_id, product_data, db, admin)


@router.delete("/delete/{product_id}", status_code=status.HTTP_204_NO_CONTENT, include_in_schema=False)
async def delete_product_legacy(
    product_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    """
    Legacy endpoint for backwards compatibility
    Redirects to DELETE /products/{product_id}
    """
    return await delete_product(product_id, db, admin)


# ============================================================
# Helper Functions
# ============================================================

def _get_product_stats(db: Session, product_id: int) -> dict:
    """
    Calculate product statistics including average ratings

    Returns detailed stats including:
    - average_rating: Overall average rating
    - review_count: Total number of reviews
    - ratings: Detailed breakdown of taste, price, and presentation
    """
    reviews = db.query(ProductReview).filter(ProductReview.product_id == product_id).all()

    if not reviews:
        return {
            "average_rating": 0.0,
            "review_count": 0,
            "ratings": {
                "overall": 0.0,
                "taste": 0.0,
                "price": 0.0,
                "presentation": 0.0,
            },
        }

    # Calculate averages
    total_reviews = len(reviews)

    # Calculate overall average
    overall_sum = sum(r.overall_rating for r in reviews if r.overall_rating)

    # Calculate individual rating categories (optional fields)
    taste_sum = sum(r.taste_rating for r in reviews if r.taste_rating)
    price_sum = sum(r.price_rating for r in reviews if r.price_rating)
    presentation_sum = sum(r.presentation_rating for r in reviews if r.presentation_rating)

    taste_count = sum(1 for r in reviews if r.taste_rating)
    price_count = sum(1 for r in reviews if r.price_rating)
    presentation_count = sum(1 for r in reviews if r.presentation_rating)

    return {
        "average_rating": round(overall_sum / total_reviews, 1) if total_reviews else 0.0,
        "review_count": total_reviews,
        "ratings": {
            "overall": round(overall_sum / total_reviews, 1) if total_reviews else 0.0,
            "taste": round(taste_sum / taste_count, 1) if taste_count else 0.0,
            "price": round(price_sum / price_count, 1) if price_count else 0.0,
            "presentation": round(presentation_sum / presentation_count, 1) if presentation_count else 0.0,
        },
    }

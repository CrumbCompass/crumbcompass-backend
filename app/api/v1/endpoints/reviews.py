"""
Review endpoints for CrumbCompass API

Handles both bakery reviews and product reviews.
"""
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_db
from app.schemas.review import (
    BakeryReviewCreate,
    BakeryReviewUpdate,
    BakeryReviewResponse,
    ProductReviewCreate,
    ProductReviewUpdate,
    ProductReviewResponse,
)
from app.models.review_models import BakeryReview, ProductReview
from app.models.bakery_models import Bakery
from app.models.product_models import Product
from app.models.user_models import User
from app.core.security import get_current_user, get_current_user_optional

router = APIRouter()


# ============================================================
# Bakery Review Endpoints
# ============================================================

@router.get("/bakery", response_model=List[BakeryReviewResponse])
def get_bakery_reviews(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
):
    """
    Get all bakery reviews with related user and bakery information

    Returns reviews ordered by creation date (newest first)
    """
    reviews = (
        db.query(BakeryReview)
        .options(
            joinedload(BakeryReview.user),
            joinedload(BakeryReview.bakery)
        )
        .order_by(BakeryReview.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )

    return reviews


@router.get("/bakery/bakery/{bakery_id}", response_model=List[BakeryReviewResponse])
def get_bakery_reviews_by_bakery(
    bakery_id: int,
    db: Session = Depends(get_db),
):
    """Get all reviews for a specific bakery"""
    bakery = db.query(Bakery).filter(Bakery.id == bakery_id).first()
    if not bakery:
        raise HTTPException(status_code=404, detail="Bakery not found")

    reviews = (
        db.query(BakeryReview)
        .options(
            joinedload(BakeryReview.user),
            joinedload(BakeryReview.bakery)
        )
        .filter(BakeryReview.bakery_id == bakery_id)
        .order_by(BakeryReview.created_at.desc())
        .all()
    )

    return reviews


@router.get("/bakery/user/{user_id}", response_model=List[BakeryReviewResponse])
def get_bakery_reviews_by_user(
    user_id: int,
    db: Session = Depends(get_db),
):
    """Get all bakery reviews by a specific user"""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    reviews = (
        db.query(BakeryReview)
        .options(
            joinedload(BakeryReview.user),
            joinedload(BakeryReview.bakery)
        )
        .filter(BakeryReview.user_id == user_id)
        .order_by(BakeryReview.created_at.desc())
        .all()
    )

    return reviews


@router.post("/bakery", response_model=BakeryReviewResponse, status_code=status.HTTP_201_CREATED)
async def create_bakery_review(
    review_data: BakeryReviewCreate,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
):
    """
    Create a new bakery review

    Supports both authenticated and anonymous reviews.
    - If authenticated, userId in payload is ignored and current user is used
    - If not authenticated, anonymous review is created (no userId)

    Rating validation:
    - overallRating: 1-10 (required)
    - serviceRating: 1-10 (optional)
    - priceRating: 1-10 (optional)
    - atmosphereRating: 1-10 (optional)
    - locationRating: 1-10 (optional)

    Authentication: Bearer token optional (for authenticated reviews).
    """
    # Validate bakery exists
    bakery = db.query(Bakery).filter(Bakery.id == review_data.bakeryId).first()
    if not bakery:
        raise HTTPException(status_code=404, detail="Bakery not found")

    # Use authenticated user if available, otherwise allow anonymous
    user_id = current_user.id if current_user else None

    # Create review instance
    # Map camelCase to snake_case
    review = BakeryReview(
        review=review_data.review,
        overall_rating=review_data.overallRating,
        service_rating=review_data.serviceRating,
        price_rating=review_data.priceRating,
        atmosphere_rating=review_data.atmosphereRating,
        location_rating=review_data.locationRating,
        user_id=user_id,  # Use authenticated user or None for anonymous
        bakery_id=review_data.bakeryId,
    )

    db.add(review)
    db.commit()
    db.refresh(review)

    # Load relationships
    db.refresh(review, ['user', 'bakery'])

    return review


@router.patch("/bakery/{review_id}", response_model=BakeryReviewResponse)
async def update_bakery_review(
    review_id: int,
    review_data: BakeryReviewUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Update a bakery review

    Requires authentication and ownership of the review.
    Supports partial updates - only provided fields will be updated.
    Users can only update their own reviews, admins can update any review.

    Authentication: Bearer token required.
    """
    review = db.query(BakeryReview).filter(BakeryReview.id == review_id).first()

    if not review:
        raise HTTPException(status_code=404, detail="Bakery review not found")

    # Verify ownership - users can only update their own reviews unless admin
    if review.user_id != current_user.id and not current_user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to update this review"
        )

    # Cannot update anonymous reviews
    if review.user_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot update anonymous reviews"
        )

    # Update only provided fields
    update_data = review_data.model_dump(exclude_unset=True)

    # Validate bakery if being updated
    if "bakeryId" in update_data:
        bakery = db.query(Bakery).filter(Bakery.id == update_data["bakeryId"]).first()
        if not bakery:
            raise HTTPException(status_code=404, detail="Bakery not found")

    # Map camelCase to snake_case and update fields
    field_mapping = {
        "review": "review",
        "overallRating": "overall_rating",
        "serviceRating": "service_rating",
        "priceRating": "price_rating",
        "atmosphereRating": "atmosphere_rating",
        "locationRating": "location_rating",
        "userId": "user_id",
        "bakeryId": "bakery_id",
    }

    for field_name, value in update_data.items():
        db_field = field_mapping.get(field_name, field_name)
        setattr(review, db_field, value)

    db.commit()
    db.refresh(review)

    # Load relationships
    db.refresh(review, ['user', 'bakery'])

    return review


@router.delete("/bakery/{review_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_bakery_review(
    review_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Delete a bakery review

    Requires authentication and ownership of the review.
    Users can only delete their own reviews, admins can delete any review.

    Authentication: Bearer token required.
    """
    review = db.query(BakeryReview).filter(BakeryReview.id == review_id).first()

    if not review:
        raise HTTPException(status_code=404, detail="Bakery review not found")

    # Verify ownership - users can only delete their own reviews unless admin
    if review.user_id != current_user.id and not current_user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to delete this review"
        )

    # Cannot delete anonymous reviews (unless admin)
    if review.user_id is None and not current_user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot delete anonymous reviews"
        )

    db.delete(review)
    db.commit()

    return None


# ============================================================
# Product Review Endpoints
# ============================================================

@router.get("/product", response_model=List[ProductReviewResponse])
def get_product_reviews(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
):
    """
    Get all product reviews with related user and product information

    Returns reviews ordered by creation date (newest first)
    """
    reviews = (
        db.query(ProductReview)
        .options(
            joinedload(ProductReview.user),
            joinedload(ProductReview.product)
        )
        .order_by(ProductReview.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )

    return reviews


@router.get("/product/product/{product_id}", response_model=List[ProductReviewResponse])
def get_product_reviews_by_product(
    product_id: int,
    db: Session = Depends(get_db),
):
    """Get all reviews for a specific product"""
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    reviews = (
        db.query(ProductReview)
        .options(
            joinedload(ProductReview.user),
            joinedload(ProductReview.product)
        )
        .filter(ProductReview.product_id == product_id)
        .order_by(ProductReview.created_at.desc())
        .all()
    )

    return reviews


@router.get("/product/user/{user_id}", response_model=List[ProductReviewResponse])
def get_product_reviews_by_user(
    user_id: int,
    db: Session = Depends(get_db),
):
    """Get all product reviews by a specific user"""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    reviews = (
        db.query(ProductReview)
        .options(
            joinedload(ProductReview.user),
            joinedload(ProductReview.product)
        )
        .filter(ProductReview.user_id == user_id)
        .order_by(ProductReview.created_at.desc())
        .all()
    )

    return reviews


@router.post("/product", response_model=ProductReviewResponse, status_code=status.HTTP_201_CREATED)
async def create_product_review(
    review_data: ProductReviewCreate,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
):
    """
    Create a new product review

    Supports both authenticated and anonymous reviews.
    - If authenticated, userId in payload is ignored and current user is used
    - If not authenticated, anonymous review is created (no userId)

    Rating validation:
    - overallRating: 1-10 (required)
    - tasteRating: 1-10 (optional)
    - priceRating: 1-10 (optional)
    - presentationRating: 1-10 (optional)

    Authentication: Bearer token optional (for authenticated reviews).
    """
    # Validate product exists
    product = db.query(Product).filter(Product.id == review_data.productId).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    # Use authenticated user if available, otherwise allow anonymous
    user_id = current_user.id if current_user else None

    # Create review instance
    # Map camelCase to snake_case
    review = ProductReview(
        review=review_data.review,
        overall_rating=review_data.overallRating,
        taste_rating=review_data.tasteRating,
        price_rating=review_data.priceRating,
        presentation_rating=review_data.presentationRating,
        user_id=user_id,  # Use authenticated user or None for anonymous
        product_id=review_data.productId,
    )

    db.add(review)
    db.commit()
    db.refresh(review)

    # Load relationships
    db.refresh(review, ['user', 'product'])

    return review


@router.patch("/product/{review_id}", response_model=ProductReviewResponse)
async def update_product_review(
    review_id: int,
    review_data: ProductReviewUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Update a product review

    Requires authentication and ownership of the review.
    Supports partial updates - only provided fields will be updated.
    Users can only update their own reviews, admins can update any review.

    Authentication: Bearer token required.
    """
    review = db.query(ProductReview).filter(ProductReview.id == review_id).first()

    if not review:
        raise HTTPException(status_code=404, detail="Product review not found")

    # Verify ownership - users can only update their own reviews unless admin
    if review.user_id != current_user.id and not current_user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to update this review"
        )

    # Cannot update anonymous reviews
    if review.user_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot update anonymous reviews"
        )

    # Update only provided fields
    update_data = review_data.model_dump(exclude_unset=True)

    # Validate product if being updated
    if "productId" in update_data:
        product = db.query(Product).filter(Product.id == update_data["productId"]).first()
        if not product:
            raise HTTPException(status_code=404, detail="Product not found")

    # Map camelCase to snake_case and update fields
    field_mapping = {
        "review": "review",
        "overallRating": "overall_rating",
        "tasteRating": "taste_rating",
        "priceRating": "price_rating",
        "presentationRating": "presentation_rating",
        "userId": "user_id",
        "productId": "product_id",
    }

    for field_name, value in update_data.items():
        db_field = field_mapping.get(field_name, field_name)
        setattr(review, db_field, value)

    db.commit()
    db.refresh(review)

    # Load relationships
    db.refresh(review, ['user', 'product'])

    return review


@router.delete("/product/{review_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_product_review(
    review_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Delete a product review

    Requires authentication and ownership of the review.
    Users can only delete their own reviews, admins can delete any review.

    Authentication: Bearer token required.
    """
    review = db.query(ProductReview).filter(ProductReview.id == review_id).first()

    if not review:
        raise HTTPException(status_code=404, detail="Product review not found")

    # Verify ownership - users can only delete their own reviews unless admin
    if review.user_id != current_user.id and not current_user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to delete this review"
        )

    # Cannot delete anonymous reviews (unless admin)
    if review.user_id is None and not current_user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot delete anonymous reviews"
        )

    db.delete(review)
    db.commit()

    return None


# ============================================================
# Backwards Compatibility Aliases (Flask URL structure)
# ============================================================

# Note: Flask used /bakeryreviews/* and /productreviews/*
# FastAPI uses /reviews/bakery/* and /reviews/product/*
# These aliases maintain backwards compatibility

# Bakery review legacy GET aliases
@router.get("/bakeryreviews/", response_model=List[BakeryReviewResponse], include_in_schema=False)
def get_all_bakery_reviews_legacy(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """
    Legacy endpoint for backwards compatibility
    Redirects to GET /reviews/bakery
    """
    return get_all_bakery_reviews(skip, limit, db)


@router.get("/bakeryreviews/bakery/{bakery_id}", response_model=List[BakeryReviewResponse], include_in_schema=False)
def get_bakery_reviews_legacy(
    bakery_id: int,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """
    Legacy endpoint for backwards compatibility
    Redirects to GET /reviews/bakery/bakery/{bakery_id}
    """
    return get_bakery_reviews(bakery_id, skip, limit, db)


@router.get("/bakeryreviews/user/{user_id}", response_model=List[BakeryReviewResponse], include_in_schema=False)
def get_bakery_reviews_by_user_legacy(
    user_id: int,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """
    Legacy endpoint for backwards compatibility
    Redirects to GET /reviews/bakery/user/{user_id}
    """
    return get_bakery_reviews_by_user(user_id, skip, limit, db)


# Bakery review legacy CUD aliases
@router.post("/bakeryreviews/create", response_model=BakeryReviewResponse, status_code=status.HTTP_201_CREATED, include_in_schema=False)
async def create_bakery_review_legacy(
    review_data: BakeryReviewCreate,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
):
    """
    Legacy endpoint for backwards compatibility
    Redirects to POST /reviews/bakery
    """
    return await create_bakery_review(review_data, db, current_user)


@router.patch("/bakeryreviews/update/{review_id}", response_model=BakeryReviewResponse, include_in_schema=False)
async def update_bakery_review_legacy(
    review_id: int,
    review_data: BakeryReviewUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Legacy endpoint for backwards compatibility
    Redirects to PATCH /reviews/bakery/{review_id}
    """
    return await update_bakery_review(review_id, review_data, db, current_user)


@router.delete("/bakeryreviews/delete/{review_id}", status_code=status.HTTP_204_NO_CONTENT, include_in_schema=False)
async def delete_bakery_review_legacy(
    review_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Legacy endpoint for backwards compatibility
    Redirects to DELETE /reviews/bakery/{review_id}
    """
    return await delete_bakery_review(review_id, db, current_user)


# Product review legacy GET aliases
@router.get("/productreviews/", response_model=List[ProductReviewResponse], include_in_schema=False)
def get_all_product_reviews_legacy(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """
    Legacy endpoint for backwards compatibility
    Redirects to GET /reviews/product
    """
    return get_all_product_reviews(skip, limit, db)


@router.get("/productreviews/product/{product_id}", response_model=List[ProductReviewResponse], include_in_schema=False)
def get_product_reviews_legacy(
    product_id: int,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """
    Legacy endpoint for backwards compatibility
    Redirects to GET /reviews/product/product/{product_id}
    """
    return get_product_reviews(product_id, skip, limit, db)


@router.get("/productreviews/user/{user_id}", response_model=List[ProductReviewResponse], include_in_schema=False)
def get_product_reviews_by_user_legacy(
    user_id: int,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """
    Legacy endpoint for backwards compatibility
    Redirects to GET /reviews/product/user/{user_id}
    """
    return get_product_reviews_by_user(user_id, skip, limit, db)


# Product review legacy CUD aliases
@router.post("/productreviews/create", response_model=ProductReviewResponse, status_code=status.HTTP_201_CREATED, include_in_schema=False)
async def create_product_review_legacy(
    review_data: ProductReviewCreate,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
):
    """
    Legacy endpoint for backwards compatibility
    Redirects to POST /reviews/product
    """
    return await create_product_review(review_data, db, current_user)


@router.patch("/productreviews/update/{review_id}", response_model=ProductReviewResponse, include_in_schema=False)
async def update_product_review_legacy(
    review_id: int,
    review_data: ProductReviewUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Legacy endpoint for backwards compatibility
    Redirects to PATCH /reviews/product/{review_id}
    """
    return await update_product_review(review_id, review_data, db, current_user)


@router.delete("/productreviews/delete/{review_id}", status_code=status.HTTP_204_NO_CONTENT, include_in_schema=False)
async def delete_product_review_legacy(
    review_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Legacy endpoint for backwards compatibility
    Redirects to DELETE /reviews/product/{review_id}
    """
    return await delete_product_review(review_id, db, current_user)

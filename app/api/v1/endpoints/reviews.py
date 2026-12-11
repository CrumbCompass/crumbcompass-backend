"""
Review endpoints for CrumbCompass API

Handles both bakery reviews and product reviews.
"""
from typing import List, Optional
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_db
from app.schemas.review import (
    BakeryReviewCreate,
    BakeryReviewUpdate,
    BakeryReviewResponse,
    ProductReviewCreate,
    ProductReviewUpdate,
    ProductReviewResponse,
    ReviewSummaryResponse,
    ModerationQueueResponse,
)
from app.models.review_models import (
    BakeryReview,
    ProductReview,
    ReviewSummary,
    REVIEW_APPROVED,
    REVIEW_PENDING,
    REVIEW_REJECTED,
)
from app.models.bakery_models import Bakery
from app.models.product_models import Product
from app.models.user_models import User
from app.core.security import get_current_user, get_current_user_optional, get_current_admin_user
from app.services.ai_reviews import (
    moderate_review,
    refresh_summary_in_background,
    refresh_all_summaries_in_background,
)

router = APIRouter()


def _visible_to(query, model, current_user: Optional[User], owner_id: Optional[int] = None):
    """Only approved reviews are public. Admins see all; a user also sees their own."""
    if current_user and current_user.is_admin:
        return query
    if current_user and owner_id is not None and current_user.id == owner_id:
        return query
    return query.filter(model.status == REVIEW_APPROVED)


# ============================================================
# AI summaries and moderation queue (A-2, A-3)
# Fixed paths, declared before the /{review_id} routes.
# ============================================================

def _summary_response(summary: Optional[ReviewSummary]) -> ReviewSummaryResponse:
    if summary is None:
        return ReviewSummaryResponse()
    return ReviewSummaryResponse(
        summary=summary.summary, reviewCount=summary.review_count, generatedAt=summary.generated_at
    )


@router.get("/summary/bakery/{bakery_id}", response_model=ReviewSummaryResponse)
def get_bakery_review_summary(bakery_id: int, db: Session = Depends(get_db)):
    """AI summary of a bakery's reviews. Stored, never generated on this request; summary is null until one exists."""
    if not db.query(Bakery.id).filter(Bakery.id == bakery_id).first():
        raise HTTPException(status_code=404, detail="Bakery not found")
    return _summary_response(db.query(ReviewSummary).filter(ReviewSummary.bakery_id == bakery_id).first())


@router.get("/summary/product/{product_id}", response_model=ReviewSummaryResponse)
def get_product_review_summary(product_id: int, db: Session = Depends(get_db)):
    """AI summary of a product's reviews. Stored, never generated on this request; summary is null until one exists."""
    if not db.query(Product.id).filter(Product.id == product_id).first():
        raise HTTPException(status_code=404, detail="Product not found")
    return _summary_response(db.query(ReviewSummary).filter(ReviewSummary.product_id == product_id).first())


@router.post("/summaries/refresh", status_code=status.HTTP_202_ACCEPTED)
def refresh_all_review_summaries(
    background_tasks: BackgroundTasks,
    admin: User = Depends(get_current_admin_user),
):
    """Admin: (re)build every summary in the background. Unchanged ones are skipped without a model call."""
    background_tasks.add_task(refresh_all_summaries_in_background)
    return {"detail": "Refreshing review summaries in the background"}


@router.get("/moderation", response_model=ModerationQueueResponse)
def get_moderation_queue(
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    """Admin: reviews held by AI moderation, oldest first."""
    bakery_reviews = (
        db.query(BakeryReview)
        .options(joinedload(BakeryReview.user), joinedload(BakeryReview.bakery))
        .filter(BakeryReview.status == REVIEW_PENDING)
        .order_by(BakeryReview.created_at.asc())
        .all()
    )
    product_reviews = (
        db.query(ProductReview)
        .options(joinedload(ProductReview.user), joinedload(ProductReview.product))
        .filter(ProductReview.status == REVIEW_PENDING)
        .order_by(ProductReview.created_at.asc())
        .all()
    )
    return {"bakeryReviews": bakery_reviews, "productReviews": product_reviews}


def _set_status(db: Session, model, review_id: int, new_status: str, relations, kind: str, background_tasks):
    review = db.query(model).filter(model.id == review_id).first()
    if not review:
        raise HTTPException(status_code=404, detail=f"{kind.capitalize()} review not found")
    review.status = new_status
    db.commit()
    db.refresh(review, relations)
    target_id = review.bakery_id if kind == "bakery" else review.product_id
    background_tasks.add_task(refresh_summary_in_background, kind, target_id)
    return review


# ============================================================
# Bakery Review Endpoints
# ============================================================

@router.get("/bakery", response_model=List[BakeryReviewResponse])
def get_bakery_reviews(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
):
    """
    Get all bakery reviews with related user and bakery information

    Returns reviews ordered by creation date (newest first).
    Approved reviews only, except for admins, who see every status.
    """
    query = db.query(BakeryReview).options(
        joinedload(BakeryReview.user),
        joinedload(BakeryReview.bakery)
    )
    reviews = (
        _visible_to(query, BakeryReview, current_user)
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
        .filter(BakeryReview.bakery_id == bakery_id, BakeryReview.status == REVIEW_APPROVED)
        .order_by(BakeryReview.created_at.desc())
        .all()
    )

    return reviews


@router.get("/bakery/user/{user_id}", response_model=List[BakeryReviewResponse])
def get_bakery_reviews_by_user(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
):
    """Get all bakery reviews by a specific user"""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    query = (
        db.query(BakeryReview)
        .options(
            joinedload(BakeryReview.user),
            joinedload(BakeryReview.bakery)
        )
        .filter(BakeryReview.user_id == user_id)
    )
    # The author (and admins) also see their held reviews, with their status.
    reviews = (
        _visible_to(query, BakeryReview, current_user, owner_id=user_id)
        .order_by(BakeryReview.created_at.desc())
        .all()
    )

    return reviews


@router.post("/bakery", response_model=BakeryReviewResponse, status_code=status.HTTP_201_CREATED)
async def create_bakery_review(
    review_data: BakeryReviewCreate,
    background_tasks: BackgroundTasks,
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

    Moderation: the text is checked by AI. A held review is saved with
    status "pending" and stays hidden until an admin approves it.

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

    # AI moderation (A-2): abusive or spam reviews are held for an admin.
    verdict = await moderate_review(review_data.review, bakery.name)
    review.status = verdict.status
    review.moderation_reason = verdict.reason

    db.add(review)
    db.commit()
    db.refresh(review)

    # Load relationships
    db.refresh(review, ['user', 'bakery'])

    if review.status == REVIEW_APPROVED:
        background_tasks.add_task(refresh_summary_in_background, "bakery", review.bakery_id)

    return review


@router.patch("/bakery/{review_id}", response_model=BakeryReviewResponse)
async def update_bakery_review(
    review_id: int,
    review_data: BakeryReviewUpdate,
    background_tasks: BackgroundTasks,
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

    # Edited text is moderated again, except when an admin edits it.
    # An admin-rejected review stays rejected.
    if "review" in update_data and not current_user.is_admin and review.status != REVIEW_REJECTED:
        verdict = await moderate_review(review.review, review.bakery.name)
        review.status = verdict.status
        review.moderation_reason = verdict.reason

    db.commit()
    db.refresh(review)

    # Load relationships
    db.refresh(review, ['user', 'bakery'])

    background_tasks.add_task(refresh_summary_in_background, "bakery", review.bakery_id)

    return review


@router.delete("/bakery/{review_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_bakery_review(
    review_id: int,
    background_tasks: BackgroundTasks,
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

    target_id = review.bakery_id
    db.delete(review)
    db.commit()
    background_tasks.add_task(refresh_summary_in_background, "bakery", target_id)

    return None


# ============================================================
# Product Review Endpoints
# ============================================================

@router.get("/product", response_model=List[ProductReviewResponse])
def get_product_reviews(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
):
    """
    Get all product reviews with related user and product information

    Returns reviews ordered by creation date (newest first).
    Approved reviews only, except for admins, who see every status.
    """
    query = db.query(ProductReview).options(
        joinedload(ProductReview.user),
        joinedload(ProductReview.product)
    )
    reviews = (
        _visible_to(query, ProductReview, current_user)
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
        .filter(ProductReview.product_id == product_id, ProductReview.status == REVIEW_APPROVED)
        .order_by(ProductReview.created_at.desc())
        .all()
    )

    return reviews


@router.get("/product/user/{user_id}", response_model=List[ProductReviewResponse])
def get_product_reviews_by_user(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
):
    """Get all product reviews by a specific user"""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    query = (
        db.query(ProductReview)
        .options(
            joinedload(ProductReview.user),
            joinedload(ProductReview.product)
        )
        .filter(ProductReview.user_id == user_id)
    )
    # The author (and admins) also see their held reviews, with their status.
    reviews = (
        _visible_to(query, ProductReview, current_user, owner_id=user_id)
        .order_by(ProductReview.created_at.desc())
        .all()
    )

    return reviews


@router.post("/product", response_model=ProductReviewResponse, status_code=status.HTTP_201_CREATED)
async def create_product_review(
    review_data: ProductReviewCreate,
    background_tasks: BackgroundTasks,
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

    Moderation: the text is checked by AI. A held review is saved with
    status "pending" and stays hidden until an admin approves it.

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

    # AI moderation (A-2): abusive or spam reviews are held for an admin.
    verdict = await moderate_review(review_data.review, product.name)
    review.status = verdict.status
    review.moderation_reason = verdict.reason

    db.add(review)
    db.commit()
    db.refresh(review)

    # Load relationships
    db.refresh(review, ['user', 'product'])

    if review.status == REVIEW_APPROVED:
        background_tasks.add_task(refresh_summary_in_background, "product", review.product_id)

    return review


@router.patch("/product/{review_id}", response_model=ProductReviewResponse)
async def update_product_review(
    review_id: int,
    review_data: ProductReviewUpdate,
    background_tasks: BackgroundTasks,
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

    # Edited text is moderated again, except when an admin edits it.
    # An admin-rejected review stays rejected.
    if "review" in update_data and not current_user.is_admin and review.status != REVIEW_REJECTED:
        verdict = await moderate_review(review.review, review.product.name)
        review.status = verdict.status
        review.moderation_reason = verdict.reason

    db.commit()
    db.refresh(review)

    # Load relationships
    db.refresh(review, ['user', 'product'])

    background_tasks.add_task(refresh_summary_in_background, "product", review.product_id)

    return review


@router.delete("/product/{review_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_product_review(
    review_id: int,
    background_tasks: BackgroundTasks,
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

    target_id = review.product_id
    db.delete(review)
    db.commit()
    background_tasks.add_task(refresh_summary_in_background, "product", target_id)

    return None


# ============================================================
# Admin moderation decisions (A-2)
# ============================================================

@router.post("/bakery/{review_id}/approve", response_model=BakeryReviewResponse)
def approve_bakery_review(
    review_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    """Admin: publish a held (or rejected) bakery review."""
    return _set_status(db, BakeryReview, review_id, REVIEW_APPROVED, ["user", "bakery"], "bakery", background_tasks)


@router.post("/bakery/{review_id}/reject", response_model=BakeryReviewResponse)
def reject_bakery_review(
    review_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    """Admin: hide a bakery review. It is kept, and the author still sees it as rejected."""
    return _set_status(db, BakeryReview, review_id, REVIEW_REJECTED, ["user", "bakery"], "bakery", background_tasks)


@router.post("/product/{review_id}/approve", response_model=ProductReviewResponse)
def approve_product_review(
    review_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    """Admin: publish a held (or rejected) product review."""
    return _set_status(db, ProductReview, review_id, REVIEW_APPROVED, ["user", "product"], "product", background_tasks)


@router.post("/product/{review_id}/reject", response_model=ProductReviewResponse)
def reject_product_review(
    review_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    """Admin: hide a product review. It is kept, and the author still sees it as rejected."""
    return _set_status(db, ProductReview, review_id, REVIEW_REJECTED, ["user", "product"], "product", background_tasks)

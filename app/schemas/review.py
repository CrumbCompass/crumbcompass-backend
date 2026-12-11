"""
Pydantic schemas for BakeryReview and ProductReview models
"""
from datetime import datetime
from typing import Optional
from pydantic import (
    BaseModel,
    Field,
    field_validator,
    ConfigDict,
    AliasGenerator,
    AliasChoices,
    AliasPath,
)
from pydantic.alias_generators import to_snake
from typing import Literal

ReviewStatus = Literal["approved", "pending", "rejected"]
_STATUS_HELP = (
    "approved = public; pending = held by AI moderation until an admin approves it; "
    "rejected = hidden by an admin"
)


# Response fields are camelCase but the ORM columns are snake_case. Read
# attributes through a snake_case validation alias so from_attributes can pull
# overall_rating, bakery_id, service_rating, and so on off the ORM instance.
_REVIEW_FROM_ORM = ConfigDict(
    from_attributes=True,
    populate_by_name=True,
    alias_generator=AliasGenerator(validation_alias=to_snake),
)


# ============================================================
# Bakery Review Schemas
# ============================================================

class BakeryReviewBase(BaseModel):
    """Base schema with common BakeryReview fields"""

    review: str = Field(..., min_length=1, description="Review text")
    overallRating: int = Field(..., ge=1, le=10, description="Overall rating (1-10)")
    userId: Optional[int] = Field(None, description="Foreign key to User (optional for anonymous)")
    bakeryId: int = Field(..., description="Foreign key to Bakery")

    # Optional specific ratings
    serviceRating: Optional[int] = Field(None, ge=1, le=10, description="Service rating (1-10)")
    priceRating: Optional[int] = Field(None, ge=1, le=10, description="Price rating (1-10)")
    atmosphereRating: Optional[int] = Field(None, ge=1, le=10, description="Atmosphere rating (1-10)")
    locationRating: Optional[int] = Field(None, ge=1, le=10, description="Location rating (1-10)")


class BakeryReviewCreate(BakeryReviewBase):
    """Schema for creating a new BakeryReview (POST request)"""
    pass


class BakeryReviewUpdate(BaseModel):
    """
    Schema for updating a BakeryReview (PATCH request)
    All fields are optional to support partial updates
    """

    review: Optional[str] = Field(None, min_length=1)
    overallRating: Optional[int] = Field(None, ge=1, le=10)
    serviceRating: Optional[int] = Field(None, ge=1, le=10)
    priceRating: Optional[int] = Field(None, ge=1, le=10)
    atmosphereRating: Optional[int] = Field(None, ge=1, le=10)
    locationRating: Optional[int] = Field(None, ge=1, le=10)


class BakeryReviewInDB(BakeryReviewBase):
    """
    Schema for BakeryReview as stored in database
    """

    id: int
    created_at: datetime
    updated_at: datetime
    status: ReviewStatus = Field("approved", description=_STATUS_HELP)
    moderationReason: Optional[str] = Field(None, description="Why AI moderation held the review (admins)")

    model_config = _REVIEW_FROM_ORM


class BakeryReviewResponse(BakeryReviewInDB):
    """
    Schema for BakeryReview API responses
    Includes optional computed fields and nested relationships
    """

    # Computed/virtual fields for frontend convenience. Pulled from the loaded
    # user and bakery relationships via a nested alias path.
    username: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("username", AliasPath("user", "username")),
        description="Username of reviewer",
    )
    bakery_name: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("bakery_name", AliasPath("bakery", "name")),
        description="Name of bakery",
    )

    model_config = _REVIEW_FROM_ORM


# ============================================================
# Product Review Schemas
# ============================================================

class ProductReviewBase(BaseModel):
    """Base schema with common ProductReview fields"""

    review: str = Field(..., min_length=1, description="Review text")
    overallRating: int = Field(..., ge=1, le=10, description="Overall rating (1-10)")
    userId: Optional[int] = Field(None, description="Foreign key to User (optional for anonymous)")
    productId: int = Field(..., description="Foreign key to Product")

    # Optional specific ratings
    tasteRating: Optional[int] = Field(None, ge=1, le=10, description="Taste rating (1-10)")
    priceRating: Optional[int] = Field(None, ge=1, le=10, description="Price rating (1-10)")
    presentationRating: Optional[int] = Field(None, ge=1, le=10, description="Presentation rating (1-10)")


class ProductReviewCreate(ProductReviewBase):
    """Schema for creating a new ProductReview (POST request)"""
    pass


class ProductReviewUpdate(BaseModel):
    """
    Schema for updating a ProductReview (PATCH request)
    All fields are optional to support partial updates
    """

    review: Optional[str] = Field(None, min_length=1)
    overallRating: Optional[int] = Field(None, ge=1, le=10)
    tasteRating: Optional[int] = Field(None, ge=1, le=10)
    priceRating: Optional[int] = Field(None, ge=1, le=10)
    presentationRating: Optional[int] = Field(None, ge=1, le=10)


class ProductReviewInDB(ProductReviewBase):
    """
    Schema for ProductReview as stored in database
    """

    id: int
    created_at: datetime
    updated_at: datetime
    status: ReviewStatus = Field("approved", description=_STATUS_HELP)
    moderationReason: Optional[str] = Field(None, description="Why AI moderation held the review (admins)")

    model_config = _REVIEW_FROM_ORM


class ProductReviewResponse(ProductReviewInDB):
    """
    Schema for ProductReview API responses
    Includes optional computed fields and nested relationships
    """

    # Computed/virtual fields for frontend convenience. Pulled from the loaded
    # user and product relationships via a nested alias path.
    username: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("username", AliasPath("user", "username")),
        description="Username of reviewer",
    )
    product_name: Optional[str] = Field(
        None,
        validation_alias=AliasChoices("product_name", AliasPath("product", "name")),
        description="Name of product",
    )

    model_config = _REVIEW_FROM_ORM


# ============================================================
# AI review summary (A-3)
# ============================================================

class ReviewSummaryResponse(BaseModel):
    """AI summary of a bakery's or product's approved reviews. summary is null until there is one."""

    summary: Optional[str] = None
    reviewCount: int = 0
    generatedAt: Optional[datetime] = None


class ModerationQueueResponse(BaseModel):
    """Reviews held by AI moderation, waiting for an admin."""

    bakeryReviews: list[BakeryReviewResponse]
    productReviews: list[ProductReviewResponse]

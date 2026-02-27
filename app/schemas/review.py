"""
Pydantic schemas for BakeryReview and ProductReview models
"""
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, field_validator, ConfigDict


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

    model_config = ConfigDict(from_attributes=True)


class BakeryReviewResponse(BakeryReviewInDB):
    """
    Schema for BakeryReview API responses
    Includes optional computed fields and nested relationships
    """

    # Computed/virtual fields for frontend convenience
    username: Optional[str] = Field(None, description="Username of reviewer")
    bakery_name: Optional[str] = Field(None, description="Name of bakery")

    # Optional nested relationships (uncomment when schemas are ready)
    # user: Optional['UserBase'] = None
    # bakery: Optional['BakeryBase'] = None

    model_config = ConfigDict(from_attributes=True)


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

    model_config = ConfigDict(from_attributes=True)


class ProductReviewResponse(ProductReviewInDB):
    """
    Schema for ProductReview API responses
    Includes optional computed fields and nested relationships
    """

    # Computed/virtual fields for frontend convenience
    username: Optional[str] = Field(None, description="Username of reviewer")
    product_name: Optional[str] = Field(None, description="Name of product")

    # Optional nested relationships (uncomment when schemas are ready)
    # user: Optional['UserBase'] = None
    # product: Optional['ProductBase'] = None

    model_config = ConfigDict(from_attributes=True)

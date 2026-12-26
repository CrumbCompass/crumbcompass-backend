"""
Pydantic schemas for Product model
"""
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, ConfigDict, AliasGenerator
from pydantic.alias_generators import to_snake


class ProductBase(BaseModel):
    """Base schema with common Product fields"""

    name: str = Field(..., min_length=1, max_length=80, description="Product name")
    description: Optional[str] = Field(None, description="Product description")
    bakeryId: int = Field(..., description="Foreign key to Bakery")
    categoryId: Optional[int] = Field(None, description="Foreign key to Category")
    subcategoryId: Optional[int] = Field(None, description="Foreign key to Subcategory")
    imageUrl: Optional[str] = Field(None, max_length=255, description="Product image URL")


class ProductCreate(ProductBase):
    """Schema for creating a new Product (POST request)"""
    pass


class ProductUpdate(BaseModel):
    """
    Schema for updating a Product (PATCH request)
    All fields are optional to support partial updates
    """

    name: Optional[str] = Field(None, min_length=1, max_length=80)
    description: Optional[str] = None
    bakeryId: Optional[int] = None
    categoryId: Optional[int] = None
    subcategoryId: Optional[int] = None
    imageUrl: Optional[str] = Field(None, max_length=255)


class ProductInDB(ProductBase):
    """
    Schema for Product as stored in database
    Includes database-generated fields
    """

    id: int
    created_at: datetime
    updated_at: datetime

    # Response fields are camelCase but the ORM columns are snake_case.
    # Read attributes via a snake_case validation alias so from_attributes
    # can pull bakery_id, image_url, average_rating, review_count, etc.
    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
        alias_generator=AliasGenerator(validation_alias=to_snake),
    )


class ProductResponse(ProductInDB):
    """
    Schema for Product API responses
    Includes optional computed fields and nested relationships
    """

    # Computed fields (calculated from reviews)
    averageRating: Optional[float] = Field(None, description="Average product rating")
    contractTest: Optional[int] = None
    reviewCount: Optional[int] = Field(None, description="Number of reviews")

    # Optional nested relationships (uncomment when schemas are ready)
    # bakery: Optional['BakeryBase'] = None
    # category: Optional['CategoryBase'] = None
    # subcategory: Optional['SubcategoryBase'] = None

    model_config = ConfigDict(from_attributes=True)

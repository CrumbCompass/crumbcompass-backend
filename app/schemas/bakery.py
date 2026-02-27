"""
Pydantic schemas for Bakery model

Follows FastAPI best practices with separate schemas for:
- Base: Common fields
- Create: Fields for POST requests
- Update: Fields for PATCH requests
- InDB: Database model representation
- Response: API response with computed fields
"""
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field, field_validator, ConfigDict


class BakeryBase(BaseModel):
    """Base schema with common Bakery fields"""

    name: str = Field(..., min_length=1, max_length=80, description="Bakery name")
    zipCode: str = Field(..., pattern=r'^\d{4}$', description="4-digit zip code")
    streetName: str = Field(..., max_length=80, description="Street name")
    streetNumber: str = Field(..., max_length=10, description="Street number")
    imageUrl: Optional[str] = Field(None, max_length=255, description="Image URL")
    websiteUrl: Optional[str] = Field(None, max_length=255, description="Website URL")

    @field_validator('zipCode')
    @classmethod
    def validate_zip_code(cls, v: str) -> str:
        """Validate that zip code is exactly 4 digits"""
        if not v.isdigit() or len(v) != 4:
            raise ValueError('Zip code must be a 4-digit number')
        return v


class BakeryCreate(BakeryBase):
    """Schema for creating a new Bakery (POST request)"""
    pass


class BakeryUpdate(BaseModel):
    """
    Schema for updating a Bakery (PATCH request)
    All fields are optional to support partial updates
    """

    name: Optional[str] = Field(None, min_length=1, max_length=80)
    zipCode: Optional[str] = Field(None, pattern=r'^\d{4}$')
    streetName: Optional[str] = Field(None, max_length=80)
    streetNumber: Optional[str] = Field(None, max_length=10)
    imageUrl: Optional[str] = Field(None, max_length=255)
    websiteUrl: Optional[str] = Field(None, max_length=255)

    @field_validator('zipCode')
    @classmethod
    def validate_zip_code(cls, v: Optional[str]) -> Optional[str]:
        """Validate that zip code is exactly 4 digits if provided"""
        if v is not None and (not v.isdigit() or len(v) != 4):
            raise ValueError('Zip code must be a 4-digit number')
        return v


class BakeryInDB(BakeryBase):
    """
    Schema for Bakery as stored in database
    Includes database-generated fields (id, timestamps)
    """

    id: int
    created_at: datetime
    updated_at: datetime

    # Pydantic V2 config
    model_config = ConfigDict(from_attributes=True)


class BakeryResponse(BakeryInDB):
    """
    Schema for Bakery API responses
    Extends InDB with optional computed/nested fields
    """

    # Optional nested relationships
    # products: Optional[List['ProductResponse']] = None
    # bakery_reviews: Optional[List['BakeryReviewResponse']] = None

    # Optional computed fields
    # average_rating: Optional[float] = None
    # review_count: Optional[int] = None

    model_config = ConfigDict(from_attributes=True)


# For future use when we add Product schema
# from app.schemas.product import ProductResponse
# BakeryResponse.model_rebuild()

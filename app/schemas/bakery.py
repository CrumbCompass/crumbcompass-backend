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
from typing import Optional
from pydantic import BaseModel, Field, field_validator, ConfigDict
from pydantic.alias_generators import to_camel


def _http_url_or_empty(v: Optional[str]) -> Optional[str]:
    """Only http(s) website links, so a stored "javascript:" URL can't become a link on the site."""
    if v is None or v.strip() == "":
        return v
    v = v.strip()
    if not v.lower().startswith(("http://", "https://")) or len(v) <= len("https://"):
        raise ValueError("Website URL must start with http:// or https://")
    return v


class BakeryBase(BaseModel):
    """Base schema with common Bakery fields"""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,  # Accept both snake_case and camelCase on input
    )

    name: str = Field(..., min_length=1, max_length=80, description="Bakery name")
    zip_code: str = Field(..., pattern=r'^\d{4}$', description="4-digit zip code")
    street_name: str = Field(..., max_length=80, description="Street name")
    street_number: str = Field(..., max_length=10, description="Street number")
    image_url: Optional[str] = Field(None, max_length=255, description="Image URL")
    website_url: Optional[str] = Field(None, max_length=255, description="Website URL")

    @field_validator('zip_code')
    @classmethod
    def validate_zip_code(cls, v: str) -> str:
        """Validate that zip code is exactly 4 digits"""
        if not v.isdigit() or len(v) != 4:
            raise ValueError('Zip code must be a 4-digit number')
        return v


class BakeryCreate(BakeryBase):
    """Schema for creating a new Bakery (POST request)"""

    @field_validator('website_url')
    @classmethod
    def validate_website_url(cls, v: Optional[str]) -> Optional[str]:
        return _http_url_or_empty(v)


class BakeryUpdate(BaseModel):
    """
    Schema for updating a Bakery (PATCH request)
    All fields are optional to support partial updates
    """

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
    )

    name: Optional[str] = Field(None, min_length=1, max_length=80)
    zip_code: Optional[str] = Field(None, pattern=r'^\d{4}$')
    street_name: Optional[str] = Field(None, max_length=80)
    street_number: Optional[str] = Field(None, max_length=10)
    image_url: Optional[str] = Field(None, max_length=255)
    website_url: Optional[str] = Field(None, max_length=255)

    @field_validator('zip_code')
    @classmethod
    def validate_zip_code(cls, v: Optional[str]) -> Optional[str]:
        """Validate that zip code is exactly 4 digits if provided"""
        if v is not None and (not v.isdigit() or len(v) != 4):
            raise ValueError('Zip code must be a 4-digit number')
        return v

    @field_validator('website_url')
    @classmethod
    def validate_website_url(cls, v: Optional[str]) -> Optional[str]:
        return _http_url_or_empty(v)


class BakeryInDB(BakeryBase):
    """
    Schema for Bakery as stored in database
    Includes database-generated fields (id, timestamps)
    """

    id: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )


class BakeryResponse(BakeryInDB):
    """
    Schema for Bakery API responses
    Extends InDB with optional computed/nested fields
    """

    average_rating: Optional[float] = None
    review_count: Optional[int] = None

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )

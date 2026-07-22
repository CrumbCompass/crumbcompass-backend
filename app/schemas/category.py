"""
Pydantic schemas for Category and Subcategory models
"""
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field, ConfigDict, AliasGenerator
from pydantic.alias_generators import to_snake


# ============================================================
# Category Schemas
# ============================================================

class CategoryBase(BaseModel):
    """Base schema with common Category fields"""

    name: str = Field(..., min_length=1, max_length=50, description="Category name")


class CategoryCreate(CategoryBase):
    """Schema for creating a new Category (POST request)"""
    pass


class CategoryUpdate(BaseModel):
    """
    Schema for updating a Category (PATCH request)
    All fields are optional to support partial updates
    """

    name: Optional[str] = Field(None, min_length=1, max_length=50)


class CategoryInDB(CategoryBase):
    """
    Schema for Category as stored in database
    """

    id: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CategoryResponse(CategoryInDB):
    """
    Schema for Category API responses
    Includes optional nested subcategories
    """

    # Optional nested relationships
    subcategories: List['SubcategoryResponse'] = Field(default_factory=list, description="List of subcategories")

    model_config = ConfigDict(from_attributes=True)


# ============================================================
# Subcategory Schemas
# ============================================================

class SubcategoryBase(BaseModel):
    """Base schema with common Subcategory fields"""

    name: str = Field(..., min_length=1, max_length=50, description="Subcategory name")
    categoryId: int = Field(..., description="Foreign key to Category")


class SubcategoryCreate(SubcategoryBase):
    """Schema for creating a new Subcategory (POST request)"""
    pass


class SubcategoryUpdate(BaseModel):
    """
    Schema for updating a Subcategory (PATCH request)
    All fields are optional to support partial updates
    """

    name: Optional[str] = Field(None, min_length=1, max_length=50)
    categoryId: Optional[int] = None


class SubcategoryInDB(SubcategoryBase):
    """
    Schema for Subcategory as stored in database
    """

    id: int
    created_at: datetime
    updated_at: datetime

    # categoryId is camelCase but the ORM column is category_id.
    # Read attributes via a snake_case validation alias.
    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
        alias_generator=AliasGenerator(validation_alias=to_snake),
    )


class SubcategoryResponse(SubcategoryInDB):
    """
    Schema for Subcategory API responses
    Includes optional parent category
    """

    # Optional nested relationships (uncomment when needed)
    # category: Optional['CategoryBase'] = None

    model_config = ConfigDict(from_attributes=True)


# Update forward references for nested relationships
CategoryResponse.model_rebuild()

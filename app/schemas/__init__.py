"""
Pydantic schemas for request/response validation
"""
from app.schemas.bakery import (
    BakeryBase,
    BakeryCreate,
    BakeryUpdate,
    BakeryInDB,
    BakeryResponse,
)
from app.schemas.product import (
    ProductBase,
    ProductCreate,
    ProductUpdate,
    ProductInDB,
    ProductResponse,
)
from app.schemas.review import (
    BakeryReviewBase,
    BakeryReviewCreate,
    BakeryReviewUpdate,
    BakeryReviewInDB,
    BakeryReviewResponse,
    ProductReviewBase,
    ProductReviewCreate,
    ProductReviewUpdate,
    ProductReviewInDB,
    ProductReviewResponse,
)
from app.schemas.user import (
    UserBase,
    UserCreate,
    UserUpdate,
    UserInDB,
    UserResponse,
)
from app.schemas.category import (
    CategoryBase,
    CategoryCreate,
    CategoryUpdate,
    CategoryInDB,
    CategoryResponse,
    SubcategoryBase,
    SubcategoryCreate,
    SubcategoryUpdate,
    SubcategoryInDB,
    SubcategoryResponse,
)

__all__ = [
    # Bakery
    "BakeryBase",
    "BakeryCreate",
    "BakeryUpdate",
    "BakeryInDB",
    "BakeryResponse",
    # Product
    "ProductBase",
    "ProductCreate",
    "ProductUpdate",
    "ProductInDB",
    "ProductResponse",
    # Reviews
    "BakeryReviewBase",
    "BakeryReviewCreate",
    "BakeryReviewUpdate",
    "BakeryReviewInDB",
    "BakeryReviewResponse",
    "ProductReviewBase",
    "ProductReviewCreate",
    "ProductReviewUpdate",
    "ProductReviewInDB",
    "ProductReviewResponse",
    # User
    "UserBase",
    "UserCreate",
    "UserUpdate",
    "UserInDB",
    "UserResponse",
    # Category
    "CategoryBase",
    "CategoryCreate",
    "CategoryUpdate",
    "CategoryInDB",
    "CategoryResponse",
    "SubcategoryBase",
    "SubcategoryCreate",
    "SubcategoryUpdate",
    "SubcategoryInDB",
    "SubcategoryResponse",
]

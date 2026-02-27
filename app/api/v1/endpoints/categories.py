"""
Category and Subcategory endpoints for CrumbCompass API

Handles both categories and subcategories for product organization.
"""
from typing import List
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.category import (
    CategoryCreate,
    CategoryUpdate,
    CategoryResponse,
    SubcategoryCreate,
    SubcategoryUpdate,
    SubcategoryResponse,
)
from app.models.category_models import Category, Subcategory
from app.models.user_models import User
from app.core.security import get_current_admin_user
from app.utils.caching import cache_endpoint, invalidate_model_cache

router = APIRouter()


# ============================================================
# Category Endpoints
# ============================================================

@router.get("/", response_model=List[CategoryResponse])
@cache_endpoint(ttl=60)
async def get_categories(
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Get all categories

    Returns all product categories ordered by name.
    Cached for 60 seconds for better performance.
    """
    categories = db.query(Category).order_by(Category.name).all()
    return categories


@router.get("/{category_id}", response_model=CategoryResponse)
@cache_endpoint(ttl=60)
async def get_category(
    category_id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Get a specific category by ID

    Cached for 60 seconds for better performance.
    """
    category = db.query(Category).filter(Category.id == category_id).first()

    if not category:
        raise HTTPException(status_code=404, detail="Category not found")

    return category


@router.post("/", response_model=CategoryResponse, status_code=status.HTTP_201_CREATED)
async def create_category(
    category_data: CategoryCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    """
    Create a new category (admin only)

    Requires authentication and admin privileges.

    Authentication: Bearer token required with admin privileges.
    """
    # Create category instance
    category = Category(name=category_data.name)

    db.add(category)
    db.commit()
    db.refresh(category)

    # Invalidate category cache after creation
    invalidate_model_cache("category")

    return category


@router.patch("/{category_id}", response_model=CategoryResponse)
async def update_category(
    category_id: int,
    category_data: CategoryUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    """
    Update a category (admin only)

    Requires authentication and admin privileges.

    Authentication: Bearer token required with admin privileges.
    """
    category = db.query(Category).filter(Category.id == category_id).first()

    if not category:
        raise HTTPException(status_code=404, detail="Category not found")

    # Update fields
    if category_data.name is not None:
        category.name = category_data.name

    db.commit()
    db.refresh(category)

    # Invalidate category cache after update
    invalidate_model_cache("category")

    return category


@router.delete("/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_category(
    category_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    """
    Delete a category (admin only)

    Requires authentication and admin privileges.
    Cascade deletes all associated subcategories.

    Authentication: Bearer token required with admin privileges.
    """
    category = db.query(Category).filter(Category.id == category_id).first()

    if not category:
        raise HTTPException(status_code=404, detail="Category not found")

    db.delete(category)
    db.commit()

    # Invalidate category cache after deletion
    invalidate_model_cache("category")
    invalidate_model_cache("subcategory")  # Also invalidate subcategories as they cascade delete

    return None


# ============================================================
# Subcategory Endpoints
# ============================================================

@router.get("/subcategories/all", response_model=List[SubcategoryResponse])
@cache_endpoint(ttl=60)
async def get_all_subcategories(
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Get all subcategories

    Returns all product subcategories ordered by name.
    Cached for 60 seconds for better performance.
    """
    subcategories = db.query(Subcategory).order_by(Subcategory.name).all()
    return subcategories


@router.get("/subcategories", response_model=List[SubcategoryResponse], include_in_schema=False)
@cache_endpoint(ttl=60)
async def get_all_subcategories_legacy(
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Legacy endpoint for backwards compatibility
    Redirects to GET /categories/subcategories/all
    """
    return await get_all_subcategories(request, db)


@router.get("/{category_id}/subcategories", response_model=List[SubcategoryResponse])
@cache_endpoint(ttl=60)
async def get_subcategories_by_category(
    category_id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Get all subcategories for a specific category

    Cached for 60 seconds for better performance.
    """
    # Check if category exists
    category = db.query(Category).filter(Category.id == category_id).first()
    if not category:
        raise HTTPException(status_code=404, detail="Category not found")

    subcategories = (
        db.query(Subcategory)
        .filter(Subcategory.category_id == category_id)
        .order_by(Subcategory.name)
        .all()
    )

    return subcategories


@router.get("/subcategories/{subcategory_id}", response_model=SubcategoryResponse)
@cache_endpoint(ttl=60)
async def get_subcategory(
    subcategory_id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Get a specific subcategory by ID

    Cached for 60 seconds for better performance.
    """
    subcategory = db.query(Subcategory).filter(Subcategory.id == subcategory_id).first()

    if not subcategory:
        raise HTTPException(status_code=404, detail="Subcategory not found")

    return subcategory


@router.post("/subcategories", response_model=SubcategoryResponse, status_code=status.HTTP_201_CREATED)
async def create_subcategory(
    subcategory_data: SubcategoryCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    """
    Create a new subcategory (admin only)

    Requires authentication and admin privileges.
    Must belong to an existing category.

    Authentication: Bearer token required with admin privileges.
    """
    # Validate category exists
    category = db.query(Category).filter(Category.id == subcategory_data.categoryId).first()
    if not category:
        raise HTTPException(status_code=404, detail="Category not found")

    # Create subcategory instance
    subcategory = Subcategory(
        name=subcategory_data.name,
        category_id=subcategory_data.categoryId,
    )

    db.add(subcategory)
    db.commit()
    db.refresh(subcategory)

    # Invalidate subcategory cache after creation
    invalidate_model_cache("subcategory")

    return subcategory


@router.patch("/subcategories/{subcategory_id}", response_model=SubcategoryResponse)
async def update_subcategory(
    subcategory_id: int,
    subcategory_data: SubcategoryUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    """
    Update a subcategory (admin only)

    Requires authentication and admin privileges.
    Supports partial updates - only provided fields will be updated.

    Authentication: Bearer token required with admin privileges.
    """
    subcategory = db.query(Subcategory).filter(Subcategory.id == subcategory_id).first()

    if not subcategory:
        raise HTTPException(status_code=404, detail="Subcategory not found")

    # Update only provided fields
    update_data = subcategory_data.model_dump(exclude_unset=True)

    # Validate category if being updated
    if "categoryId" in update_data:
        category = db.query(Category).filter(Category.id == update_data["categoryId"]).first()
        if not category:
            raise HTTPException(status_code=404, detail="Category not found")

        subcategory.category_id = update_data["categoryId"]

    if "name" in update_data:
        subcategory.name = update_data["name"]

    db.commit()
    db.refresh(subcategory)

    # Invalidate subcategory cache after update
    invalidate_model_cache("subcategory")

    return subcategory


@router.delete("/subcategories/{subcategory_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_subcategory(
    subcategory_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    """
    Delete a subcategory (admin only)

    Requires authentication and admin privileges.

    Authentication: Bearer token required with admin privileges.
    """
    subcategory = db.query(Subcategory).filter(Subcategory.id == subcategory_id).first()

    if not subcategory:
        raise HTTPException(status_code=404, detail="Subcategory not found")

    db.delete(subcategory)
    db.commit()

    # Invalidate subcategory cache after deletion
    invalidate_model_cache("subcategory")

    return None


# ============================================================
# Backwards Compatibility Aliases
# ============================================================

# Category aliases
@router.post("/create", response_model=CategoryResponse, status_code=status.HTTP_201_CREATED, include_in_schema=False)
async def create_category_legacy(
    category_data: CategoryCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    """
    Legacy endpoint for backwards compatibility
    Redirects to POST /categories/
    """
    return await create_category(category_data, db, admin)


@router.patch("/update/{category_id}", response_model=CategoryResponse, include_in_schema=False)
async def update_category_legacy(
    category_id: int,
    category_data: CategoryUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    """
    Legacy endpoint for backwards compatibility
    Redirects to PATCH /categories/{category_id}
    """
    return await update_category(category_id, category_data, db, admin)


@router.delete("/delete/{category_id}", status_code=status.HTTP_204_NO_CONTENT, include_in_schema=False)
async def delete_category_legacy(
    category_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    """
    Legacy endpoint for backwards compatibility
    Redirects to DELETE /categories/{category_id}
    """
    return await delete_category(category_id, db, admin)


# Subcategory aliases
@router.post("/subcategories/create", response_model=SubcategoryResponse, status_code=status.HTTP_201_CREATED, include_in_schema=False)
async def create_subcategory_legacy(
    subcategory_data: SubcategoryCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    """
    Legacy endpoint for backwards compatibility
    Redirects to POST /categories/subcategories
    """
    return await create_subcategory(subcategory_data, db, admin)


@router.patch("/subcategories/update/{subcategory_id}", response_model=SubcategoryResponse, include_in_schema=False)
async def update_subcategory_legacy(
    subcategory_id: int,
    subcategory_data: SubcategoryUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    """
    Legacy endpoint for backwards compatibility
    Redirects to PATCH /categories/subcategories/{subcategory_id}
    """
    return await update_subcategory(subcategory_id, subcategory_data, db, admin)


@router.delete("/subcategories/delete/{subcategory_id}", status_code=status.HTTP_204_NO_CONTENT, include_in_schema=False)
async def delete_subcategory_legacy(
    subcategory_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    """
    Legacy endpoint for backwards compatibility
    Redirects to DELETE /categories/subcategories/{subcategory_id}
    """
    return await delete_subcategory(subcategory_id, db, admin)

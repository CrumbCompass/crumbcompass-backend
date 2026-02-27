"""
User endpoints for CrumbCompass API

Handles user profile management and user-related operations.
"""
from typing import List
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.user import UserUpdate, UserResponse, PasswordChange
from app.models.user_models import User
from app.core.security import get_current_user, get_current_admin_user

router = APIRouter()


@router.get("/", response_model=List[UserResponse])
async def get_users(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    """
    Get all users (admin only)

    Requires authentication and admin privileges.
    Returns basic user information without passwords.

    Authentication: Bearer token required with admin privileges.
    """
    users = db.query(User).offset(skip).limit(limit).all()
    return users


@router.get("/search", response_model=List[UserResponse])
async def search_users(
    q: str = Query(..., min_length=2, description="Search term (username or email)"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Search users by username or email

    Requires authentication.
    Returns users matching the search term (case-insensitive).

    Authentication: Bearer token required.
    """
    users = (
        db.query(User)
        .filter(
            (User.username.ilike(f"%{q}%")) | (User.email.ilike(f"%{q}%"))
        )
        .all()
    )

    return users


@router.get("/{user_id}", response_model=UserResponse)
async def get_user(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Get a specific user by ID

    Requires authentication.
    Users can view their own profile or admins can view any profile.

    Authentication: Bearer token required.
    """
    user = db.query(User).filter(User.id == user_id).first()

    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # Verify authorization - users can only view their own profile unless admin
    if user_id != current_user.id and not current_user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to view this profile"
        )

    return user


@router.patch("/{user_id}", response_model=UserResponse)
async def update_user(
    user_id: int,
    user_data: UserUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Update a user profile

    Requires authentication and ownership (or admin privileges).
    Supports partial updates - only provided fields will be updated.

    Note: Password changes should use the /change-password endpoint.

    Authentication: Bearer token required. Users can update their own profile,
    or admins can update any profile.
    """
    user = db.query(User).filter(User.id == user_id).first()

    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # Verify authorization - users can only update their own profile unless admin
    if user_id != current_user.id and not current_user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to update this profile"
        )

    # Update only provided fields
    update_data = user_data.model_dump(exclude_unset=True)

    # Map camelCase to snake_case and update fields
    field_mapping = {
        "username": "username",
        "email": "email",
        "profilePicture": "profile_picture",
        "isAdmin": "is_admin",
    }

    for field_name, value in update_data.items():
        db_field = field_mapping.get(field_name, field_name)
        setattr(user, db_field, value)

    db.commit()
    db.refresh(user)

    return user


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Delete a user account

    Requires authentication and ownership (or admin privileges).
    This will cascade delete all user's reviews.

    Authentication: Bearer token required. Users can delete their own account,
    or admins can delete any account.
    """
    user = db.query(User).filter(User.id == user_id).first()

    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # Verify authorization - users can only delete their own account unless admin
    if user_id != current_user.id and not current_user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to delete this account"
        )

    db.delete(user)
    db.commit()

    return None


@router.post("/{user_id}/change-password", status_code=status.HTTP_200_OK)
async def change_password(
    user_id: int,
    password_data: PasswordChange,
    credentials: HTTPAuthorizationCredentials = Depends(HTTPBearer()),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Change a user's password using Supabase Auth

    Requires authentication and ownership.
    Updates the password in Supabase (not stored locally).

    Note: The current password is not verified here because Supabase
    handles password verification through the authentication token.
    Only authenticated users with valid tokens can change their password.

    Authentication: Bearer token required. Users can only change their own password.
    """
    from app.core.security import auth_client

    user = db.query(User).filter(User.id == user_id).first()

    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # Verify authorization - users can only change their own password
    if user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to change this password"
        )

    # Validate new password
    if not password_data.newPassword or len(password_data.newPassword) < 6:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must be at least 6 characters long"
        )

    try:
        # Extract the access token from the Bearer authentication header
        access_token = credentials.credentials

        # Update password in Supabase using the authenticated user's token
        result = await auth_client.update_password(
            token=access_token,
            new_password=password_data.newPassword
        )

        return {
            "message": "Password updated successfully",
            "detail": "Your password has been changed in Supabase Auth"
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Password change failed: {str(e)}"
        )


# ============================================================
# Backwards Compatibility Aliases
# ============================================================

@router.patch("/update/{user_id}", response_model=UserResponse, include_in_schema=False)
async def update_user_legacy(
    user_id: int,
    user_data: UserUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Legacy endpoint for backwards compatibility
    Redirects to PATCH /users/{user_id}
    """
    return await update_user(user_id, user_data, db, current_user)


@router.delete("/delete/{user_id}", status_code=status.HTTP_204_NO_CONTENT, include_in_schema=False)
async def delete_user_legacy(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Legacy endpoint for backwards compatibility
    Redirects to DELETE /users/{user_id}
    """
    return await delete_user(user_id, db, current_user)


@router.post("/change-password/{user_id}", status_code=status.HTTP_200_OK, include_in_schema=False)
async def change_password_legacy(
    user_id: int,
    password_data: PasswordChange,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Legacy endpoint for backwards compatibility
    Redirects to POST /users/{user_id}/change-password
    """
    return await change_password(user_id, password_data, db, current_user)

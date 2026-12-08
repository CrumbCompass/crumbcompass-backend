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


@router.get("", response_model=List[UserResponse], include_in_schema=False)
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

    Body: `{"current_password": "...", "new_password": "..."}` (new: min 8 characters).
    The current password is checked with Supabase before the change, so a
    stolen access token alone cannot change the password.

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

    # Length rules come from PasswordChange (new_password: min 8 characters).
    if password_data.new_password == password_data.current_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must be different from the current password"
        )

    # A valid token alone is not enough to change the password: confirm the current one.
    if not await auth_client.verify_password(current_user.email, password_data.current_password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect"
        )

    try:
        # Update the password of the user who owns this access token (no shared session)
        await auth_client.update_password(
            token=credentials.credentials,
            new_password=password_data.new_password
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

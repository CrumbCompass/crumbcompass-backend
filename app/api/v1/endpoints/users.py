"""
User endpoints for CrumbCompass API

Handles user profile management and user-related operations.
"""
from datetime import datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.user import AccountDelete, AdminUserCreate, UserExport, UserUpdate, UserResponse, PasswordChange
from app.models.user_models import User
from app.core.security import auth_client, get_current_user, get_current_admin_user
from app.core.rate_limit import enforce

router = APIRouter()


async def limit_password_change(current_user: User = Depends(get_current_user)) -> None:
    """Password changes per user: each one checks the current password with Supabase."""
    enforce("change-password", f"user:{current_user.id}", "RATE_LIMIT_LOGIN_CHANGE_USER")


async def limit_account_delete(current_user: User = Depends(get_current_user)) -> None:
    """Account deletions per user: each one checks the current password with the login provider."""
    enforce("delete-account", f"user:{current_user.id}", "RATE_LIMIT_ACCOUNT_DELETE")


async def limit_account_export(current_user: User = Depends(get_current_user)) -> None:
    """Data downloads per user."""
    enforce("export", f"user:{current_user.id}", "RATE_LIMIT_ACCOUNT_EXPORT")


async def _delete_login_and_profile(db: Session, user: User) -> None:
    """
    Delete a user's login, profile and reviews: all of it, or nothing.

    If the login stayed, the next sign-in would make a new, empty profile. The
    rows are only committed once the login is gone, so a refusal by the login
    provider leaves the account as it was. If that commit fails, the login is
    gone and the profile is not: an admin finishes it by deleting the user.
    """
    auth_user_id = user.auth_user_id
    db.delete(user)
    db.flush()
    # A profile from before the link (C-8) has no login id: only the profile can go.
    # Asked twice, because a call that timed out may have worked: then the second finds it gone.
    if auth_user_id and not (
        await auth_client.admin_delete_user(auth_user_id) or await auth_client.admin_delete_user(auth_user_id)
    ):
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not delete the login; nothing was deleted. Please try again in a moment.",
        )
    db.commit()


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


@router.post("", response_model=UserResponse, status_code=status.HTTP_201_CREATED, include_in_schema=False)
@router.post("/", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def create_user(
    user_data: AdminUserCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    """
    Create a user (admin only)

    Creates the login in Supabase Auth with the secret key (email already
    confirmed, so the user can log in at once with the given password), then
    the profile in our database. `isAdmin` is honoured here, unlike public
    registration.

    Errors: 409 username or email taken, 400 rejected by Supabase,
    503 SUPABASE_SECRET_KEY missing or refused.

    Authentication: Bearer token required with admin privileges.
    """
    if db.query(User).filter(User.username == user_data.username).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username already taken")
    if db.query(User).filter(User.email == user_data.email).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    auth_user = await auth_client.admin_create_user(
        email=user_data.email,
        password=user_data.password,
        user_metadata={"username": user_data.username},
    )

    new_user = User(
        username=user_data.username,
        email=user_data.email,
        password="",  # managed by Supabase Auth
        profile_picture=user_data.profilePicture or 1,
        is_admin=user_data.isAdmin,
    )
    new_user.auth_user_id = auth_user["id"]
    try:
        db.add(new_user)
        db.commit()
    except Exception:
        db.rollback()
        # Don't leave a login without a profile behind
        await auth_client.admin_delete_user(auth_user["id"])
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not save the user profile; the user was not created"
        ) from None
    db.refresh(new_user)
    return new_user

@router.get("/search", response_model=List[UserResponse])
async def search_users(
    q: str = Query(..., min_length=2, description="Search term (username or email)"),
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    """
    Search users by username or email (admin only, like the list of users)

    Returns users matching the search term (case-insensitive).

    Authentication: Bearer token required with admin privileges.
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
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(HTTPBearer(auto_error=False)),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Update a user profile

    Requires authentication and ownership (or admin privileges).
    Supports partial updates - only provided fields will be updated.

    Email changes go through Supabase Auth first, so the login and the
    profile never disagree (C-8):
    - Your own email: Supabase emails a confirmation link to the new address.
      The response keeps the old `email` and sets `pendingEmail`; the profile
      switches to the new email on the first request after the link is used.
      (If the Supabase project doesn't require confirmation, it changes at once.)
    - Someone else's email (admin): changed at once with the admin API
      (SUPABASE_SECRET_KEY). 409 if that user's profile isn't linked to a
      Supabase login yet; they get linked the next time they sign in.

    Errors: 409 username or email taken, 400/429 rejected by Supabase.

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
    new_email = update_data.pop("email", None)
    if new_email is not None and new_email.lower() == user.email.lower():
        new_email = None  # the web sends the unchanged email with every save

    new_username = update_data.get("username")
    if new_username is not None and new_username != user.username:
        if db.query(User).filter(User.username == new_username, User.id != user.id).first():
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username already taken")

    pending_email = None
    if new_email is not None:
        if db.query(User).filter(func.lower(User.email) == new_email.lower(), User.id != user.id).first():
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

        if user.id == current_user.id:
            if credentials is None:
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
            result = await auth_client.update_email(credentials.credentials, new_email)
            if (result["email"] or "").lower() == new_email.lower():
                user.email = result["email"]  # no confirmation required by the project
            else:
                pending_email = result["new_email"] or new_email
        else:
            if not user.auth_user_id:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="This user's profile isn't linked to their login yet. "
                           "It links the next time they sign in; change the email after that.",
                )
            await auth_client.admin_update_email(user.auth_user_id, new_email)
            user.email = new_email

    # Map camelCase to snake_case and update the remaining fields
    field_mapping = {
        "username": "username",
        "profilePicture": "profile_picture",
    }

    for field_name, value in update_data.items():
        db_field = field_mapping.get(field_name, field_name)
        setattr(user, db_field, value)

    db.commit()
    db.refresh(user)

    response = UserResponse.model_validate(user)
    response.pendingEmail = pending_email
    return response


@router.get("/{user_id}/export", response_model=UserExport, dependencies=[Depends(limit_account_export)])
async def export_user(
    user_id: int,
    response: Response,
    current_user: User = Depends(get_current_user),
):
    """
    Download your own data (GDPR): the profile and every review you wrote, held
    and hidden ones included.

    Authentication: Bearer token required. Only your own data, also for admins.
    """
    if user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to download this user's data"
        )

    response.headers["Content-Disposition"] = 'attachment; filename="crumbcompass-data.json"'
    response.headers["Cache-Control"] = "no-store"
    return {
        "exportedAt": datetime.now(timezone.utc),
        "profile": current_user,
        "bakeryReviews": current_user.bakery_reviews,
        "productReviews": current_user.product_reviews,
    }


@router.post(
    "/{user_id}/delete-account",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(limit_account_delete)],
)
async def delete_account(
    user_id: int,
    body: AccountDelete,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Delete your own account (GDPR): the login, the profile and all your reviews.
    This can't be undone.

    Body: `{"current_password": "..."}`. The password is checked first, so a
    stolen access token alone cannot delete an account.

    Errors: 400 wrong password, 403 someone else's account, 503 the login could
    not be deleted (then nothing was).

    Authentication: Bearer token required. Only your own account.
    """
    if user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to delete this account"
        )

    if not await auth_client.verify_password(current_user.email, body.current_password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect"
        )

    await _delete_login_and_profile(db, current_user)


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(
    user_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    """
    Delete a user (admin only): the login, the profile and all their reviews.

    Users delete their own account with POST /users/{id}/delete-account, which
    asks for the password.

    Errors: 503 the login could not be deleted (then nothing was).

    Authentication: Bearer token required with admin privileges.
    """
    user = db.query(User).filter(User.id == user_id).first()

    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    await _delete_login_and_profile(db, user)


@router.post(
    "/{user_id}/change-password",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(limit_password_change)],
)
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

    Body: `{"current_password": "...", "new_password": "..."}` (new: see the password rule in `NewPassword`).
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

    # The password rule comes from PasswordChange (NewPassword).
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
        ) from e

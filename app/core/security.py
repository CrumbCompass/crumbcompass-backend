"""
Authentication dependencies for the routes.

The login provider itself sits behind app/core/auth_provider.py; today that is
Supabase Auth (app/core/supabase_auth.py). Swap the provider here.
"""
from typing import Optional

from fastapi import HTTPException, status, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.core.database import get_db  # not app.api.deps: that module imports this one (B-4)
from app.core.auth_provider import AuthProvider
from app.core.supabase_auth import SupabaseAuth
from app.models.user_models import User


# HTTP Bearer token security scheme
security = HTTPBearer()

# Global auth instance
auth_client: AuthProvider = SupabaseAuth()


def find_profile(db: Session, auth_user: dict) -> Optional[User]:
    """
    The profile that belongs to a login, found by the provider's user id (C-8).

    - Linked profile: found by id. If the login's email has changed (a
      confirmed email change), the profile's email is updated to match.
    - Older profile not linked yet: found once by email (only among unlinked
      rows) and linked to the id, so later email changes can't orphan it.

    Returns None when there is no profile for this user.
    """
    auth_id = auth_user.get("id")
    email = auth_user.get("email")

    user = None
    if auth_id:
        user = db.query(User).filter(User.auth_user_id == auth_id).first()
    if user is None and email:
        user = (
            db.query(User)
            .filter(User.email == email, User.auth_user_id.is_(None))
            .first()
        )
        if user is not None and auth_id:
            user.auth_user_id = auth_id
            _commit_or_rollback(db, f"link profile {user.id} to its login")
            return user
    if user is not None and email and user.email != email:
        taken = db.query(User).filter(User.email == email, User.id != user.id).first()
        if taken:
            print(f"Warning: profile {user.id} email not synced: {email} belongs to profile {taken.id}")
        else:
            user.email = email
            _commit_or_rollback(db, f"sync profile {user.id} email from the login")
    return user


def _commit_or_rollback(db: Session, what: str) -> None:
    try:
        db.commit()
    except Exception as e:  # a concurrent request did the same; the next one retries
        db.rollback()
        print(f"Warning: could not {what}: {e}")


async def get_current_auth_user(
    credentials: HTTPAuthorizationCredentials = Depends(security)
) -> dict:
    """
    Dependency to get the current authenticated user from the login provider.

    This only validates the token and returns the provider's user data.
    Use get_current_user() if you need the full user profile from database.

    Usage:
        @router.get("/me")
        async def get_me(user: dict = Depends(get_current_auth_user)):
            return user

    Args:
        credentials: HTTP Bearer credentials from request header

    Returns:
        Current user data from the provider (id, email, user_metadata)

    Raises:
        HTTPException: If authentication fails
    """
    token = credentials.credentials
    user = await auth_client.verify_token(token)
    return user


async def get_current_user(
    auth_user: dict = Depends(get_current_auth_user),
    db: Session = Depends(get_db)
) -> User:
    """
    Dependency to get the current authenticated user with full profile from database.

    This validates the token AND fetches the complete user profile from our database.

    Usage:
        @router.get("/profile")
        async def get_profile(user: User = Depends(get_current_user)):
            return user

    Args:
        auth_user: User data from the provider (from get_current_auth_user)
        db: Database session

    Returns:
        Complete User model from database

    Raises:
        HTTPException: If user not found in database
    """
    # Get user email from the provider's data
    email = auth_user.get("email")

    if not email:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user data from authentication service"
        )

    user = find_profile(db, auth_user)

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User profile not found. Please complete registration."
        )

    return user


async def get_current_active_user(
    current_user: User = Depends(get_current_user)
) -> User:
    """
    Dependency to get current active user.
    Add additional checks here (e.g., user not banned, email verified, etc.)

    Args:
        current_user: User from get_current_user dependency

    Returns:
        Current active user

    Raises:
        HTTPException: If user is inactive/banned
    """
    # TODO: Add checks for user status if you add these fields
    # if current_user.is_banned:
    #     raise HTTPException(
    #         status_code=status.HTTP_403_FORBIDDEN,
    #         detail="User account is banned"
    #     )

    # if not current_user.email_verified:
    #     raise HTTPException(
    #         status_code=status.HTTP_403_FORBIDDEN,
    #         detail="Email not verified"
    #     )

    return current_user


async def get_current_admin_user(
    current_user: User = Depends(get_current_active_user)
) -> User:
    """
    Dependency to verify user has admin privileges.

    Usage:
        @router.post("/bakeries")
        async def create_bakery(
            bakery: BakeryCreate,
            admin: User = Depends(get_current_admin_user)
        ):
            # Only admins can reach this endpoint
            pass

    Args:
        current_user: User from get_current_active_user dependency

    Returns:
        Admin user

    Raises:
        HTTPException: If user is not an admin
    """
    if not current_user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions. Admin access required."
        )

    return current_user


# Optional: Get current user or None (for endpoints that work with/without auth)
async def get_current_user_optional(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(HTTPBearer(auto_error=False)),
    db: Session = Depends(get_db)
) -> Optional[User]:
    """
    Dependency to get current user if authenticated, or None if not.

    Useful for endpoints that behave differently for authenticated users
    but don't require authentication.

    Usage:
        @router.get("/products")
        async def get_products(
            user: Optional[User] = Depends(get_current_user_optional)
        ):
            # Show personalized results if user is logged in
            if user:
                return get_personalized_products(user)
            return get_public_products()

    Args:
        credentials: Optional HTTP Bearer credentials
        db: Database session

    Returns:
        User if authenticated, None otherwise
    """
    if not credentials:
        return None

    try:
        token = credentials.credentials
        auth_user = await auth_client.verify_token(token)
        return find_profile(db, auth_user)
    except Exception:  # noqa: S110 - optional auth: any failure means anonymous
        pass

    return None


async def get_review_author(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(HTTPBearer(auto_error=False)),
    db: Session = Depends(get_db)
) -> Optional[User]:
    """
    Who writes a new review: the user, or None for a guest who sends no login.

    Unlike get_current_user_optional, a login that is no longer valid is an error (401).
    The web then renews it and sends the review again, instead of the review being
    saved without its author.
    """
    if not credentials:
        return None
    return await get_current_user(await auth_client.verify_token(credentials.credentials), db)

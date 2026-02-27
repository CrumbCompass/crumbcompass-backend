"""
Security and authentication utilities using Supabase Auth
"""
from typing import Optional
from fastapi import HTTPException, status, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

try:
    from supabase import create_client, Client
    SUPABASE_AVAILABLE = True
except ImportError:
    SUPABASE_AVAILABLE = False
    print("Warning: supabase package not installed. Run: pip install supabase")

from app.core.config import settings
from app.api.deps import get_db
from app.models.user_models import User


# HTTP Bearer token security scheme
security = HTTPBearer()


class SupabaseAuth:
    """
    Supabase authentication client wrapper.

    Handles user authentication, registration, and token validation
    using Supabase Auth service.
    """

    def __init__(self):
        """Initialize Supabase client"""
        self.supabase_url = settings.SUPABASE_URL
        self.supabase_key = settings.SUPABASE_KEY
        self._client: Optional[Client] = None

        # Initialize client on instantiation
        if SUPABASE_AVAILABLE and self.supabase_url and self.supabase_key:
            self.initialize_client()

    def initialize_client(self):
        """Initialize the Supabase client with credentials"""
        try:
            self._client: Client = create_client(
                self.supabase_url,
                self.supabase_key
            )
            print("✅ Supabase client initialized successfully")
        except Exception as e:
            print(f"⚠️  Could not initialize Supabase client: {e}")
            print("Authentication endpoints will not work until Supabase is configured.")

    async def verify_token(self, token: str) -> dict:
        """
        Verify JWT token with Supabase and return user data.

        Args:
            token: JWT access token from Authorization header

        Returns:
            User data from Supabase

        Raises:
            HTTPException: If token is invalid or expired
        """
        if not self._client:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Supabase authentication service not configured"
            )

        try:
            # Verify token with Supabase
            response = self._client.auth.get_user(token)

            if not response or not response.user:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Could not validate credentials",
                    headers={"WWW-Authenticate": "Bearer"},
                )

            # Return user data
            return {
                "id": response.user.id,
                "email": response.user.email,
                "user_metadata": response.user.user_metadata or {},
            }

        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Token validation failed: {str(e)}",
                headers={"WWW-Authenticate": "Bearer"},
            )

    async def sign_up(self, email: str, password: str, user_metadata: dict = None) -> dict:
        """
        Register a new user with Supabase.

        Args:
            email: User's email address
            password: User's password
            user_metadata: Additional user metadata (username, etc.)

        Returns:
            User data and session tokens
        """
        if not self._client:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Supabase authentication service not configured"
            )

        try:
            # Sign up with Supabase
            response = self._client.auth.sign_up({
                "email": email,
                "password": password,
                "options": {
                    "data": user_metadata or {}
                }
            })

            if not response or not response.user:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="User registration failed"
                )

            return {
                "user": {
                    "id": response.user.id,
                    "email": response.user.email,
                    "user_metadata": response.user.user_metadata or {},
                },
                "session": {
                    "access_token": response.session.access_token if response.session else None,
                    "refresh_token": response.session.refresh_token if response.session else None,
                }
            }

        except HTTPException:
            raise
        except Exception as e:
            # Handle specific Supabase errors
            error_msg = str(e)
            if "already registered" in error_msg.lower() or "already exists" in error_msg.lower():
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Email already registered"
                )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Registration failed: {error_msg}"
            )

    async def sign_in(self, email: str, password: str) -> dict:
        """
        Sign in user with email and password.

        Args:
            email: User's email address
            password: User's password

        Returns:
            Session tokens and user data
        """
        if not self._client:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Supabase authentication service not configured"
            )

        try:
            # Sign in with Supabase
            response = self._client.auth.sign_in_with_password({
                "email": email,
                "password": password
            })

            if not response or not response.user:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid credentials"
                )

            return {
                "user": {
                    "id": response.user.id,
                    "email": response.user.email,
                    "user_metadata": response.user.user_metadata or {},
                },
                "session": {
                    "access_token": response.session.access_token if response.session else None,
                    "refresh_token": response.session.refresh_token if response.session else None,
                }
            }

        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid credentials"
            )

    async def sign_out(self, token: str) -> None:
        """
        Sign out user (invalidate token).

        Args:
            token: JWT access token to invalidate
        """
        if not self._client:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Supabase authentication service not configured"
            )

        try:
            self._client.auth.sign_out()
        except Exception as e:
            # Sign out errors are typically not critical
            print(f"Warning: Sign out error: {e}")

    async def update_password(self, token: str, new_password: str) -> dict:
        """
        Update user's password in Supabase.

        Args:
            token: JWT access token of the authenticated user
            new_password: New password to set

        Returns:
            Success message

        Raises:
            HTTPException: If password update fails
        """
        if not self._client:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Supabase authentication service not configured"
            )

        try:
            # First, verify the token and get user
            user_data = await self.verify_token(token)

            # Update password using Supabase Admin API
            # Note: This requires the user to be authenticated with a valid token
            response = self._client.auth.update_user({
                "password": new_password
            })

            if not response or not response.user:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Password update failed"
                )

            return {
                "message": "Password updated successfully",
                "user": {
                    "id": response.user.id,
                    "email": response.user.email
                }
            }

        except HTTPException:
            raise
        except Exception as e:
            error_msg = str(e)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Password update failed: {error_msg}"
            )


# Global auth instance
auth_client = SupabaseAuth()


async def get_current_user_supabase(
    credentials: HTTPAuthorizationCredentials = Depends(security)
) -> dict:
    """
    Dependency to get the current authenticated user from Supabase.

    This only validates the token with Supabase and returns Supabase user data.
    Use get_current_user() if you need the full user profile from database.

    Usage:
        @router.get("/me")
        async def get_me(user: dict = Depends(get_current_user_supabase)):
            return user

    Args:
        credentials: HTTP Bearer credentials from request header

    Returns:
        Current user data from Supabase (id, email, user_metadata)

    Raises:
        HTTPException: If authentication fails
    """
    token = credentials.credentials
    user = await auth_client.verify_token(token)
    return user


async def get_current_user(
    supabase_user: dict = Depends(get_current_user_supabase),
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
        supabase_user: User data from Supabase (from get_current_user_supabase)
        db: Database session

    Returns:
        Complete User model from database

    Raises:
        HTTPException: If user not found in database
    """
    # Get user email from Supabase data
    email = supabase_user.get("email")

    if not email:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user data from authentication service"
        )

    # Fetch user from our database
    user = db.query(User).filter(User.email == email).first()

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
        supabase_user = await auth_client.verify_token(token)
        email = supabase_user.get("email")

        if email:
            user = db.query(User).filter(User.email == email).first()
            return user
    except:
        pass

    return None

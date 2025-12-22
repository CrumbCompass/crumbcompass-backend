"""
Security and authentication utilities using Supabase Auth
"""
from typing import Optional
from fastapi import HTTPException, status, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from app.core.config import settings


# HTTP Bearer token security scheme
security = HTTPBearer()


class SupabaseAuth:
    """
    Supabase authentication client wrapper.

    This will be initialized once Supabase credentials are provided.
    For now, it's a placeholder for the authentication logic.
    """

    def __init__(self):
        """Initialize Supabase client when credentials are available"""
        self.supabase_url = settings.SUPABASE_URL
        self.supabase_key = settings.SUPABASE_KEY
        self._client = None

    def initialize_client(self):
        """
        Initialize the Supabase client.

        TODO: Uncomment this once supabase package is installed:

        from supabase import create_client, Client
        self._client: Client = create_client(
            self.supabase_url,
            self.supabase_key
        )
        """
        pass

    async def verify_token(self, token: str) -> dict:
        """
        Verify JWT token with Supabase and return user data.

        Args:
            token: JWT access token from Authorization header

        Returns:
            User data from Supabase

        Raises:
            HTTPException: If token is invalid or expired

        TODO: Implement this once supabase package is installed:

        try:
            user = self._client.auth.get_user(token)
            return user.dict()
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Could not validate credentials",
                headers={"WWW-Authenticate": "Bearer"},
            )
        """
        # Placeholder implementation
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail="Supabase authentication not yet configured"
        )

    async def sign_up(self, email: str, password: str) -> dict:
        """
        Register a new user with Supabase.

        Args:
            email: User's email address
            password: User's password

        Returns:
            User data and session tokens

        TODO: Implement this once supabase package is installed:

        try:
            response = self._client.auth.sign_up({
                "email": email,
                "password": password
            })
            return response.dict()
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(e)
            )
        """
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail="Supabase authentication not yet configured"
        )

    async def sign_in(self, email: str, password: str) -> dict:
        """
        Sign in user with email and password.

        Args:
            email: User's email address
            password: User's password

        Returns:
            Session tokens and user data

        TODO: Implement this once supabase package is installed:

        try:
            response = self._client.auth.sign_in_with_password({
                "email": email,
                "password": password
            })
            return response.dict()
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid credentials"
            )
        """
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail="Supabase authentication not yet configured"
        )


# Global auth instance
auth_client = SupabaseAuth()


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security)
) -> dict:
    """
    Dependency to get the current authenticated user.

    Usage:
        @router.get("/me")
        async def get_me(user: dict = Depends(get_current_user)):
            return user

    Args:
        credentials: HTTP Bearer credentials from request header

    Returns:
        Current user data from Supabase

    Raises:
        HTTPException: If authentication fails
    """
    token = credentials.credentials
    user = await auth_client.verify_token(token)
    return user


async def get_current_active_user(
    current_user: dict = Depends(get_current_user)
) -> dict:
    """
    Dependency to get current active user.
    Add additional checks here (e.g., user not banned, email verified, etc.)

    Args:
        current_user: User from get_current_user dependency

    Returns:
        Current active user data

    Raises:
        HTTPException: If user is inactive/banned
    """
    # TODO: Add checks for user status if needed
    # if not current_user.get("is_active"):
    #     raise HTTPException(status_code=400, detail="Inactive user")
    return current_user


# Optional: Admin user check
async def get_current_admin_user(
    current_user: dict = Depends(get_current_active_user)
) -> dict:
    """
    Dependency to verify user has admin privileges.

    Usage:
        @router.post("/admin/bakeries")
        async def create_bakery(
            bakery: BakeryCreate,
            admin: dict = Depends(get_current_admin_user)
        ):
            # Only admins can reach this endpoint
            pass

    Args:
        current_user: User from get_current_active_user dependency

    Returns:
        Admin user data

    Raises:
        HTTPException: If user is not an admin
    """
    # TODO: Implement admin check based on your user model
    # if not current_user.get("is_admin"):
    #     raise HTTPException(
    #         status_code=status.HTTP_403_FORBIDDEN,
    #         detail="Not enough permissions"
    #     )
    return current_user

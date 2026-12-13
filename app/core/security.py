"""
Security and authentication utilities using Supabase Auth
"""
from typing import Optional

import httpx
from fastapi import HTTPException, status, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.core.config import settings
from app.api.deps import get_db
from app.models.user_models import User


# HTTP Bearer token security scheme
security = HTTPBearer()


class SupabaseAuth:
    """
    Supabase Auth (GoTrue) client over its REST API, /auth/v1.

    Concurrency rule (C-4): nothing is stored between calls. Every request
    carries the caller's own access token, so one user's sign-in, sign-out or
    password change can never act on another user's session.

    API keys: the project's publishable key (sb_publishable_...) goes only in
    the `apikey` header; Supabase rejects it in `Authorization`. The user's
    access token, when there is one, goes in `Authorization`.
    """

    def __init__(self):
        self.supabase_url = settings.SUPABASE_URL.rstrip("/")
        self.supabase_key = settings.SUPABASE_KEY
        if self.configured:
            print("✅ Supabase Auth configured (publishable key)")

    @property
    def configured(self) -> bool:
        return bool(self.supabase_url and self.supabase_key)

    def _require_configured(self) -> None:
        if not self.configured:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Supabase authentication service not configured"
            )

    async def _auth_request(
        self,
        method: str,
        path: str,
        *,
        token: Optional[str] = None,
        json: Optional[dict] = None,
        params: Optional[dict] = None,
        api_key: Optional[str] = None,
    ) -> httpx.Response:
        """
        Call the GoTrue REST API (/auth/v1), as the given user when a token is passed.

        api_key replaces the publishable key in the `apikey` header; the admin
        calls pass the secret key there (never in `Authorization`).
        """
        headers = {"apikey": api_key or self.supabase_key}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        async with httpx.AsyncClient(base_url=f"{self.supabase_url}/auth/v1", timeout=10) as client:
            return await client.request(method, path, headers=headers, json=json, params=params)

    async def _call(self, method: str, path: str, **kwargs) -> httpx.Response:
        try:
            return await self._auth_request(method, path, **kwargs)
        except httpx.HTTPError as e:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Authentication service unreachable: {e}"
            ) from e

    @staticmethod
    def _error_message(response: httpx.Response) -> str:
        try:
            body = response.json()
        except ValueError:
            return response.text or f"HTTP {response.status_code}"
        return body.get("msg") or body.get("error_description") or body.get("message") or str(body)

    @staticmethod
    def _user_dict(user: dict) -> dict:
        return {
            "id": user.get("id"),
            "email": user.get("email"),
            "user_metadata": user.get("user_metadata") or {},
        }

    async def verify_token(self, token: str) -> dict:
        """
        Verify an access token with Supabase and return the user it belongs to.

        Raises:
            HTTPException 401: if the token is invalid or expired
        """
        self._require_configured()

        response = await self._call("GET", "/user", token=token)
        if response.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Could not validate credentials",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return self._user_dict(response.json())

    async def sign_up(self, email: str, password: str, user_metadata: dict = None) -> dict:
        """
        Register a new user with Supabase.

        Returns:
            User data and session tokens (tokens are None while email confirmation is pending)
        """
        self._require_configured()

        response = await self._call(
            "POST", "/signup",
            json={"email": email, "password": password, "data": user_metadata or {}},
        )
        if response.status_code >= 400:
            message = self._error_message(response)
            if "already registered" in message.lower() or "already exists" in message.lower():
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Email already registered"
                )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Registration failed: {message}"
            )

        data = response.json()
        # With email confirmation on, GoTrue returns the user itself and no session
        user = data.get("user") or data
        if not user.get("id"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="User registration failed"
            )
        return {
            "user": self._user_dict(user),
            "session": {
                "access_token": data.get("access_token"),
                "refresh_token": data.get("refresh_token"),
            },
        }

    async def sign_in(self, email: str, password: str) -> dict:
        """
        Sign in user with email and password.

        Returns:
            Session tokens and user data
        """
        self._require_configured()

        response = await self._call(
            "POST", "/token",
            params={"grant_type": "password"},
            json={"email": email, "password": password},
        )
        if response.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid credentials"
            )

        data = response.json()
        return {
            "user": self._user_dict(data.get("user") or {}),
            "session": {
                "access_token": data.get("access_token"),
                "refresh_token": data.get("refresh_token"),
            },
        }

    async def verify_password(self, email: str, password: str) -> bool:
        """Check a user's current password without keeping the resulting session."""
        try:
            await self.sign_in(email, password)
            return True
        except HTTPException as e:
            if e.status_code == status.HTTP_401_UNAUTHORIZED:
                return False
            raise

    async def sign_out(self, token: str) -> None:
        """
        Sign out user: revoke the session that this access token belongs to.

        Args:
            token: JWT access token to invalidate
        """
        self._require_configured()

        try:
            await self._auth_request("POST", "/logout", token=token, params={"scope": "local"})
        except Exception as e:
            # Sign out errors are not critical; the client drops its tokens anyway
            print(f"Warning: Sign out error: {e}")

    async def update_password(self, token: str, new_password: str) -> dict:
        """
        Update the password of the user who owns this access token.

        Args:
            token: JWT access token of the authenticated user
            new_password: New password to set

        Returns:
            Success message

        Raises:
            HTTPException: If password update fails
        """
        self._require_configured()

        try:
            response = await self._auth_request(
                "PUT", "/user", token=token, json={"password": new_password}
            )
        except httpx.HTTPError as e:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Authentication service unreachable: {e}"
            ) from e

        if response.status_code == status.HTTP_401_UNAUTHORIZED:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session expired, please log in again",
                headers={"WWW-Authenticate": "Bearer"},
            )
        if response.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Password update failed: {self._error_message(response)}"
            )

        user = response.json()
        return {
            "message": "Password updated successfully",
            "user": {"id": user.get("id"), "email": user.get("email")},
        }

    def _email_change_error(self, response: httpx.Response) -> HTTPException:
        message = self._error_message(response)
        lowered = message.lower()
        if "already" in lowered or "exists" in lowered:
            return HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")
        if response.status_code == status.HTTP_429_TOO_MANY_REQUESTS:
            return HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=f"Email change failed: {message}")
        return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Email change failed: {message}")

    async def update_email(self, token: str, new_email: str) -> dict:
        """
        Ask Supabase to change the email of the user who owns this access token.

        With "Secure email change" on (Supabase's default), Supabase emails a
        confirmation link and keeps the old email until it is used: the answer
        has the old `email` and the requested `new_email`. With it off, `email`
        is the new address at once.

        Returns:
            {"email": current email in Supabase, "new_email": pending email or None}
        """
        self._require_configured()
        response = await self._call("PUT", "/user", token=token, json={"email": new_email})
        if response.status_code == status.HTTP_401_UNAUTHORIZED:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session expired, please log in again",
                headers={"WWW-Authenticate": "Bearer"},
            )
        if response.status_code >= 400:
            raise self._email_change_error(response)
        user = response.json()
        return {"email": user.get("email"), "new_email": user.get("new_email") or None}

    async def refresh_session(self, refresh_token: str) -> dict:
        """Exchange a refresh token for a new access token and refresh token."""
        self._require_configured()

        try:
            response = await self._auth_request(
                "POST", "/token",
                params={"grant_type": "refresh_token"},
                json={"refresh_token": refresh_token},
            )
        except httpx.HTTPError as e:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Authentication service unreachable: {e}"
            ) from e

        if response.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session expired, please log in again",
                headers={"WWW-Authenticate": "Bearer"},
            )

        data = response.json()
        return {
            "access_token": data["access_token"],
            "refresh_token": data["refresh_token"],
            "expires_in": data.get("expires_in"),
            "token_type": data.get("token_type", "bearer"),
        }

    async def send_password_reset(self, email: str, redirect_to: Optional[str] = None) -> None:
        """Ask Supabase to email a password reset link."""
        self._require_configured()

        params = {"redirect_to": redirect_to} if redirect_to else None
        try:
            response = await self._auth_request("POST", "/recover", json={"email": email}, params=params)
            if response.status_code >= 400:
                # Logged, not raised: the API must not reveal whether an email is registered
                print(f"Warning: password reset request failed: {self._error_message(response)}")
        except httpx.HTTPError as e:
            print(f"Warning: password reset request failed: {e}")


    # ------------------------------------------------------------------ admin API
    # Uses the secret key (sb_secret_..., SUPABASE_SECRET_KEY), server-side only.

    @property
    def secret_key(self) -> str:
        return settings.SUPABASE_SECRET_KEY

    def _require_admin_configured(self) -> None:
        self._require_configured()
        if not self.secret_key:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Admin user management is not configured (SUPABASE_SECRET_KEY is missing)"
            )

    async def _admin_call(self, method: str, path: str, **kwargs) -> httpx.Response:
        self._require_admin_configured()
        response = await self._call(method, path, api_key=self.secret_key, **kwargs)
        if response.status_code in (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN):
            # GoTrue refused the key itself: a wrong or revoked SUPABASE_SECRET_KEY
            print(f"Warning: Supabase admin API refused the secret key: {self._error_message(response)}")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Admin user management is not configured correctly"
            )
        return response

    async def admin_create_user(self, email: str, password: str, user_metadata: dict = None) -> dict:
        """
        Create a confirmed Supabase Auth user (admin API, POST /admin/users).

        The user can log in right away; no confirmation email is sent.

        Raises:
            HTTPException 409: the email is already registered in Supabase Auth
            HTTPException 400: Supabase rejected the input (e.g. weak password)
            HTTPException 503: the secret key is missing or refused
        """
        response = await self._admin_call(
            "POST", "/admin/users",
            json={
                "email": email,
                "password": password,
                "email_confirm": True,
                "user_metadata": user_metadata or {},
            },
        )
        if response.status_code >= 400:
            message = self._error_message(response)
            if "already" in message.lower() or "exists" in message.lower():
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Email already registered"
                )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"User creation failed: {message}"
            )

        user = response.json()
        if not user.get("id"):
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="User creation failed: unexpected response from the authentication service"
            )
        return self._user_dict(user)

    async def admin_update_email(self, user_id: str, new_email: str) -> dict:
        """
        Change a Supabase Auth user's email at once (admin API, no confirmation email).

        Raises:
            HTTPException 404: no such Supabase user
            HTTPException 409: the email is already registered in Supabase Auth
            HTTPException 400: Supabase rejected the input
            HTTPException 503: the secret key is missing or refused
        """
        response = await self._admin_call(
            "PUT", f"/admin/users/{user_id}",
            json={"email": new_email, "email_confirm": True},
        )
        if response.status_code == status.HTTP_404_NOT_FOUND:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="This user has no login in Supabase Auth"
            )
        if response.status_code >= 400:
            raise self._email_change_error(response)
        return self._user_dict(response.json())

    async def admin_delete_user(self, user_id: str) -> bool:
        """Delete a Supabase Auth user (admin API). Returns False instead of raising."""
        try:
            response = await self._admin_call("DELETE", f"/admin/users/{user_id}")
        except HTTPException as e:
            print(f"Warning: could not delete Supabase user {user_id}: {e.detail}")
            return False
        if response.status_code >= 400:
            print(f"Warning: could not delete Supabase user {user_id}: {self._error_message(response)}")
            return False
        return True

# Global auth instance
auth_client = SupabaseAuth()


def find_profile(db: Session, supabase_user: dict) -> Optional[User]:
    """
    The profile that belongs to a Supabase Auth user, found by Supabase user id (C-8).

    - Linked profile: found by id. If the email in Supabase has changed (a
      confirmed email change), the profile's email is updated to match.
    - Older profile not linked yet: found once by email (only among unlinked
      rows) and linked to the id, so later email changes can't orphan it.

    Returns None when there is no profile for this user.
    """
    supabase_id = supabase_user.get("id")
    email = supabase_user.get("email")

    user = None
    if supabase_id:
        user = db.query(User).filter(User.supabase_user_id == supabase_id).first()
    if user is None and email:
        user = (
            db.query(User)
            .filter(User.email == email, User.supabase_user_id.is_(None))
            .first()
        )
        if user is not None and supabase_id:
            user.supabase_user_id = supabase_id
            _commit_or_rollback(db, f"link profile {user.id} to its Supabase user")
            return user
    if user is not None and email and user.email != email:
        taken = db.query(User).filter(User.email == email, User.id != user.id).first()
        if taken:
            print(f"Warning: profile {user.id} email not synced: {email} belongs to profile {taken.id}")
        else:
            user.email = email
            _commit_or_rollback(db, f"sync profile {user.id} email from Supabase")
    return user


def _commit_or_rollback(db: Session, what: str) -> None:
    try:
        db.commit()
    except Exception as e:  # a concurrent request did the same; the next one retries
        db.rollback()
        print(f"Warning: could not {what}: {e}")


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

    user = find_profile(db, supabase_user)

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
        return find_profile(db, supabase_user)
    except Exception:  # noqa: S110 - optional auth: any failure means anonymous
        pass

    return None

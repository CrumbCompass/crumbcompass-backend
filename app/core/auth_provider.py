"""
The login provider the backend talks to, as an interface.

The rest of the app (routes in app/api/v1/endpoints/auth.py and users.py, the
dependencies in app/core/security.py) only uses these methods, so moving to
another provider (Auth0, Cognito, Entra External ID, Keycloak, self-hosted
GoTrue, ...) means writing one new class and changing one line in security.py.
The web never talks to the provider: it only calls /api/v1/auth/*.

Today's implementation is app/core/supabase_auth.py (Supabase Auth).

Contract for every implementation:

- Users are plain dicts: {"id": provider user id (str), "email": str,
  "user_metadata": dict}. The id is stored on the profile as
  User.auth_user_id and must never change for a user.
- Sessions are {"access_token": str | None, "refresh_token": str | None}.
- Errors are raised as fastapi.HTTPException with the status codes given in
  each method's docstring, so routes don't need provider-specific handling.
  503 always means "the provider is not configured or unreachable".
- Nothing is stored between calls: every call carries the caller's own token,
  so one user's session can never act on another user's (C-4).
"""
from abc import ABC, abstractmethod
from typing import Optional


class AuthProvider(ABC):

    @property
    @abstractmethod
    def configured(self) -> bool:
        """True when the provider has the settings it needs to work."""

    # ------------------------------------------------------------ user sessions

    @abstractmethod
    async def verify_token(self, token: str) -> dict:
        """The user an access token belongs to. 401 if invalid or expired."""

    @abstractmethod
    async def sign_up(self, email: str, password: str, user_metadata: Optional[dict] = None) -> dict:
        """
        Register a user. Returns {"user": user, "session": session}; the
        session tokens are None while email confirmation is pending.
        409 email taken, 400 rejected (e.g. weak password).
        """

    @abstractmethod
    async def sign_in(self, email: str, password: str) -> dict:
        """Returns {"user": user, "session": session}. 401 wrong credentials."""

    @abstractmethod
    async def verify_password(self, email: str, password: str) -> bool:
        """Check a password without keeping the session it creates."""

    @abstractmethod
    async def sign_out(self, token: str) -> None:
        """Revoke the session this access token belongs to. Never raises."""

    @abstractmethod
    async def refresh_session(self, refresh_token: str) -> dict:
        """
        New tokens: {"access_token", "refresh_token", "expires_in", "token_type"}.
        401 if the refresh token is invalid or used.
        """

    @abstractmethod
    async def update_password(self, token: str, new_password: str) -> dict:
        """Change the caller's password. 401 session expired, 400 rejected."""

    @abstractmethod
    async def update_email(self, token: str, new_email: str) -> dict:
        """
        Change the caller's email. Returns {"email": current email,
        "new_email": pending email or None} (pending = waiting for the user to
        confirm by email). 401, 409 taken, 429 rate limited, 400 rejected.
        """

    @abstractmethod
    async def send_password_reset(self, email: str, redirect_to: Optional[str] = None) -> None:
        """Email a reset link. Never raises, and never reveals whether the email exists."""

    @abstractmethod
    async def complete_password_reset(self, token: str, new_password: str) -> dict:
        """
        Set a new password with the access token from a reset link, then end the
        user's sessions. 401 link expired or invalid, 400 not from an email link
        or password rejected.
        """

    # ------------------------------------------------------------ admin (server-side key)

    @abstractmethod
    async def admin_create_user(self, email: str, password: str, user_metadata: Optional[dict] = None) -> dict:
        """Create a confirmed user, no email sent. Returns user. 409, 400, 503."""

    @abstractmethod
    async def admin_update_email(self, user_id: str, new_email: str) -> dict:
        """Change a user's email at once, no confirmation. Returns user. 404, 409, 400, 503."""

    @abstractmethod
    async def admin_delete_user(self, user_id: str) -> bool:
        """Delete a user's login. True also when it was already gone; False instead of raising."""

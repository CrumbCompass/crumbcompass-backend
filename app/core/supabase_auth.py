"""
Supabase Auth, behind the AuthProvider interface (app/core/auth_provider.py).

Everything Supabase-specific about logins lives in this file.
"""
import time
from typing import Optional

import httpx
import jwt
from fastapi import HTTPException, status

from app.core.auth_provider import AuthProvider
from app.core.config import settings
from app.core.rate_limit import current_client_ip
from app.utils.logging import app_logger

# Supabase signs access tokens with ES256 (or RS256) keys published at
# <SUPABASE_URL>/auth/v1/.well-known/jwks.json. HS256 (the legacy shared
# secret) is not checked locally.
ASYMMETRIC_ALGORITHMS = ("ES256", "RS256")
# Supabase's edge caches the key set for 10 minutes; a rotated-in key shows
# up as an unknown kid, which triggers a refetch (at most every 30 s).
JWKS_CACHE_SECONDS = 600
JWKS_MIN_REFETCH_SECONDS = 30
# Clock difference tolerated between Supabase and this server.
JWT_LEEWAY_SECONDS = 10
# How a session was started, from the token's `amr` claim. Supabase gives a
# session from an emailed link or code (reset, magic link, sign-up confirmation)
# the method "otp"; older versions also wrote "recovery" or "magiclink". Each
# proves the person controls the email, which is what a password reset needs.
EMAIL_LINK_AUTH_METHODS = {"otp", "recovery", "magiclink"}


def _invalid_token() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )


class SupabaseAuth(AuthProvider):
    """
    Supabase Auth (GoTrue) client over its REST API, /auth/v1.

    Concurrency rule (C-4): nothing is stored between calls. Every request
    carries the caller's own access token, so one user's sign-in, sign-out or
    password change can never act on another user's session.

    API keys: the project's publishable key (sb_publishable_...) goes only in
    the `apikey` header; Supabase rejects it in `Authorization`. The user's
    access token, when there is one, goes in `Authorization`.

    Token checks (verify_token) happen locally: the token's signature is
    checked against the project's public signing keys (JWKS), so a request
    needs no round trip to Supabase. See verify_token for the trade-off.
    """

    def __init__(self):
        self.supabase_url = settings.SUPABASE_URL.rstrip("/")
        self.supabase_key = settings.SUPABASE_KEY
        self._jwks: dict = {}  # kid -> jwt.PyJWK
        self._jwks_fetched_at = float("-inf")
        # Set when Supabase refuses SUPABASE_SECRET_KEY on a forwarded call.
        self._secret_key_refused = False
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

        Supabase Auth rate limits sign-ups, sign-ins and resets per IP. Every
        call comes from this server, so without help all visitors would share
        one limit. When SUPABASE_FORWARD_CLIENT_IP is on and the secret key is
        set, the visitor's IP goes in `Sb-Forwarded-For`; Supabase only honours
        that header with a secret key, so the call uses it. The Supabase project
        must have "Enable IP address forwarding" on (Authentication > Rate Limits).
        """
        headers = {"apikey": api_key or self.supabase_key}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        visitor_ip = current_client_ip.get()
        forward = bool(
            visitor_ip
            and settings.SUPABASE_FORWARD_CLIENT_IP
            and settings.SUPABASE_SECRET_KEY
            and not self._secret_key_refused
        )
        async with httpx.AsyncClient(base_url=f"{self.supabase_url}/auth/v1", timeout=10) as client:
            if forward:
                forwarded = {**headers, "apikey": api_key or settings.SUPABASE_SECRET_KEY,
                             "Sb-Forwarded-For": visitor_ip}
                response = await client.request(method, path, headers=forwarded, json=json, params=params)
                if not (api_key is None and self._is_api_key_refusal(response)):
                    return response
                # The gateway refused SUPABASE_SECRET_KEY (wrong, revoked, or from
                # another project). Logins must keep working: stop forwarding in
                # this process and repeat the call with the publishable key.
                self._secret_key_refused = True
                app_logger.error(
                    "Supabase refused SUPABASE_SECRET_KEY (HTTP 401); visitor IP forwarding is off "
                    "until restart. Check the key on this service."
                )
            return await client.request(method, path, headers=headers, json=json, params=params)

    @staticmethod
    def _is_api_key_refusal(response: httpx.Response) -> bool:
        """A 401 from Supabase's API gateway about the apikey, not a user's credentials."""
        if response.status_code != status.HTTP_401_UNAUTHORIZED:
            return False
        return "api key" in response.text.lower() or "apikey" in response.text.lower()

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
    def _error_code(response: httpx.Response) -> str:
        try:
            body = response.json()
        except ValueError:
            return ""
        return (body.get("error_code") or body.get("code") or "") if isinstance(body, dict) else ""

    @staticmethod
    def _user_dict(user: dict) -> dict:
        return {
            "id": user.get("id"),
            "email": user.get("email"),
            "user_metadata": user.get("user_metadata") or {},
        }

    async def verify_token(self, token: str) -> dict:
        """
        Verify an access token and return the user it belongs to.

        Checked locally when possible: the signature against the project's
        public keys (JWKS, ES256/RS256), plus expiry, issuer and audience.
        That needs no call to Supabase per request, and it is the standard
        way any OIDC-style provider is checked, which keeps a later move cheap.

        Trade-off: a token stays valid until it expires (Supabase default: 1
        hour) even after logout or user deletion. Profiles are still looked up
        in our database on every request, so a deleted profile is refused.

        Falls back to asking Supabase (GET /auth/v1/user) when the token is
        signed with the legacy shared secret (HS256), or when the keys can't
        be fetched.

        Raises:
            HTTPException 401: if the token is invalid or expired
        """
        self._require_configured()

        claims = await self._verify_locally(token)
        if claims is not None:
            return self._user_dict({
                "id": claims.get("sub"),
                "email": claims.get("email"),
                "user_metadata": claims.get("user_metadata"),
            })

        response = await self._call("GET", "/user", token=token)
        if response.status_code >= 400:
            raise _invalid_token()
        return self._user_dict(response.json())

    @property
    def issuer(self) -> str:
        return f"{self.supabase_url}/auth/v1"

    async def _verify_locally(self, token: str) -> Optional[dict]:
        """
        The token's verified claims, or None when it can't be checked locally.

        Raises 401 for a token that is malformed, badly signed or expired.
        """
        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError:
            raise _invalid_token() from None
        kid = header.get("kid")
        if header.get("alg") not in ASYMMETRIC_ALGORITHMS or not kid:
            return None  # legacy HS256 token: only Supabase can check it

        key = await self._signing_key(kid)
        if key is None:
            return None  # keys unavailable or unknown key: ask Supabase

        try:
            return jwt.decode(
                token,
                key.key,
                algorithms=[key.algorithm_name],  # the key decides, never the token
                audience="authenticated",
                issuer=self.issuer,
                leeway=JWT_LEEWAY_SECONDS,
                options={"require": ["exp", "iat", "sub", "aud", "iss"]},
            )
        except jwt.PyJWTError:
            raise _invalid_token() from None

    async def _signing_key(self, kid: str) -> Optional["jwt.PyJWK"]:
        """The public key with this id, refreshing the cached key set when needed."""
        age = time.monotonic() - self._jwks_fetched_at
        if age > JWKS_CACHE_SECONDS or (kid not in self._jwks and age > JWKS_MIN_REFETCH_SECONDS):
            await self._fetch_jwks()
        return self._jwks.get(kid)

    async def _fetch_jwks(self) -> None:
        """Load the project's public signing keys. Keeps the old ones on failure."""
        self._jwks_fetched_at = time.monotonic()  # also on failure, so errors don't refetch per request
        url = f"{self.issuer}/.well-known/jwks.json"
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                response = await client.get(url)
            response.raise_for_status()
            keys = {}
            for jwk in response.json().get("keys", []):
                if jwk.get("alg") not in ASYMMETRIC_ALGORITHMS or not jwk.get("kid"):
                    continue
                try:
                    keys[jwk["kid"]] = jwt.PyJWK(jwk)
                except jwt.PyJWTError as e:
                    print(f"Warning: skipping signing key {jwk.get('kid')}: {e}")
            self._jwks = keys
        except (httpx.HTTPError, ValueError) as e:
            print(f"Warning: could not load signing keys from {url}: {e}")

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
            # GoTrue checks the password before this, so it doesn't reveal
            # whether an address has an account.
            if self._error_code(response) == "email_not_confirmed":
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Email not confirmed. Open the link we emailed you, then log in."
                )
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


    async def complete_password_reset(self, token: str, new_password: str) -> dict:
        """
        Set a new password with the access token from a reset link.

        The reset email's link logs the user in through Supabase and hands the
        web client a session token. Only a session started from an emailed link
        may set a password without the current one: a token from a normal
        password login is refused, so a stolen login token can't be used to take
        over the account. Afterwards every session of the user is ended.
        """
        self._require_configured()

        claims = await self._verify_locally(token)  # 401 if malformed, badly signed or expired
        if claims is None:
            # The token's claims can only be trusted when checked against the
            # project's public keys: Supabase's GET /user doesn't return `amr`.
            # Both projects sign with ES256 (legacy HS256 keys are off), so this
            # only happens while the key set can't be fetched.
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Could not check the reset link right now. Please try again in a moment.",
            )

        methods = {
            entry.get("method") if isinstance(entry, dict) else entry
            for entry in claims.get("amr") or []
        }
        if not methods & EMAIL_LINK_AUTH_METHODS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This is not a password reset link. Request a new reset email.",
            )

        result = await self.update_password(token, new_password)

        try:
            # End every session, so whoever may have known the old password is logged out.
            await self._auth_request("POST", "/logout", token=token, params={"scope": "global"})
        except Exception as e:
            print(f"Warning: sign out after password reset failed: {e}")
        return result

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
        """
        Delete a Supabase Auth user (admin API). Returns False instead of raising.

        A user who is already gone (404) counts as deleted, so a deletion that
        stopped halfway can be repeated.
        """
        try:
            response = await self._admin_call("DELETE", f"/admin/users/{user_id}")
        except HTTPException as e:
            print(f"Warning: could not delete Supabase user {user_id}: {e.detail}")
            return False
        if response.status_code == status.HTTP_404_NOT_FOUND:
            return True
        if response.status_code >= 400:
            print(f"Warning: could not delete Supabase user {user_id}: {self._error_message(response)}")
            return False
        return True

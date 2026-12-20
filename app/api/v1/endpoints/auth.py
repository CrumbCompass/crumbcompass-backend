"""
Authentication endpoints for CrumbCompass API

Production-ready implementation using Supabase Auth.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.core.config import settings
from app.core.rate_limit import enforce, limit_by_ip
from app.core.security import auth_client, find_profile, get_current_user
from app.schemas.user import (
    UserCreate,
    UserLogin,
    UserResponse,
    RefreshRequest,
    ForgotPasswordRequest,
    ResetPasswordRequest,
)
from app.models.user_models import User

router = APIRouter()


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(limit_by_ip("register", "RATE_LIMIT_REGISTER_IP"))],
)
async def register(
    user_data: UserCreate,
    db: Session = Depends(get_db),
):
    """
    Register a new user with Supabase Auth

    This endpoint:
    1. Creates user in Supabase Auth (handles password hashing, email verification)
    2. Creates corresponding user profile in our database
    3. Returns access token and user profile

    The password is securely hashed by Supabase - we never store plain text passwords.
    """
    # Check if username already exists in our database
    existing_username = db.query(User).filter(User.username == user_data.username).first()
    if existing_username:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username already taken"
        )

    # Check if email already exists in our database
    existing_email = db.query(User).filter(User.email == user_data.email).first()
    if existing_email:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered"
        )

    # Register with Supabase Auth
    # This creates the auth user and handles password hashing
    auth_response = await auth_client.sign_up(
        email=user_data.email,
        password=user_data.password,
        user_metadata={"username": user_data.username}
    )

    # Create user profile in our database
    # Note: Password is NOT stored here - it's in Supabase Auth
    new_user = User(
        username=user_data.username,
        email=user_data.email,
        password="",  # Empty - managed by Supabase
        profile_picture=user_data.profilePicture or 1,
        is_admin=False,  # never taken from the request
    )
    new_user.auth_user_id = auth_response["user"]["id"]

    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    return {
        "message": "Registration successful",
        "user": {
            "id": new_user.id,
            "username": new_user.username,
            "email": new_user.email,
            "profilePicture": new_user.profile_picture,
            "isAdmin": new_user.is_admin,
        },
        "access_token": auth_response["session"]["access_token"],
        "refresh_token": auth_response["session"]["refresh_token"],
    }


@router.post("/login", dependencies=[Depends(limit_by_ip("login", "RATE_LIMIT_LOGIN_IP"))])
async def login(
    credentials: UserLogin,
    db: Session = Depends(get_db),
):
    """
    Login with email and password using Supabase Auth

    This endpoint:
    1. Validates credentials with Supabase Auth
    2. Returns access token and refresh token
    3. Returns user profile from our database

    Note: Username login is not supported by Supabase Auth.
    If a username is provided, we'll look up the email first.
    """
    email = credentials.email
    # Per account too, so guessing one account's password from many IPs is slow.
    enforce("login", f"email:{email.strip().lower()}", "RATE_LIMIT_LOGIN_EMAIL")

    # Authenticate with Supabase
    auth_response = await auth_client.sign_in(
        email=email,
        password=credentials.password
    )

    # Get user profile from our database (by Supabase user id; links older profiles)
    auth_user = auth_response.get("user") or {}
    email = auth_user.get("email") or email
    user = find_profile(db, {**auth_user, "email": email})

    if not user:
        # User exists in Supabase but not in our DB — auto-create profile
        auth_meta = auth_user.get("user_metadata", {})
        username = auth_meta.get("username") or email.split("@")[0]
        # Ensure username is unique
        base_username = username[:24]
        suffix = 0
        while db.query(User).filter(User.username == base_username).first():
            suffix += 1
            base_username = f"{username[:22]}_{suffix}"
        user = User(
            username=base_username,
            email=email,
            password="",
        )
        user.auth_user_id = auth_user.get("id")
        db.add(user)
        db.commit()
        db.refresh(user)

    return {
        "message": "Login successful",
        "user": {
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "profilePicture": user.profile_picture,
            "isAdmin": user.is_admin,
        },
        "access_token": auth_response["session"]["access_token"],
        "refresh_token": auth_response["session"]["refresh_token"],
    }


@router.get("/profile", response_model=UserResponse)
async def get_profile(
    current_user: User = Depends(get_current_user),
):
    """
    Get current authenticated user's profile

    This endpoint is protected by Supabase Auth.
    The token is validated and user profile is returned.

    Requires:
    - Valid JWT access token in Authorization header (Bearer token)
    """
    return current_user


@router.post("/logout")
async def logout(
    credentials: HTTPAuthorizationCredentials = Depends(HTTPBearer()),
    current_user: User = Depends(get_current_user),
):
    """
    Logout current user

    Revokes this session (and its refresh token) in Supabase Auth.
    The frontend should also clear stored tokens.

    Requires:
    - Valid JWT access token in Authorization header
    """
    await auth_client.sign_out(credentials.credentials)
    return {
        "message": "Logged out successfully"
    }


# ============================================================
# Additional Auth Endpoints
# ============================================================

@router.post("/refresh", dependencies=[Depends(limit_by_ip("refresh", "RATE_LIMIT_REFRESH_IP"))])
async def refresh_token(body: RefreshRequest):
    """
    Refresh access token using refresh token

    Body: `{"refresh_token": "..."}` (what the web client's api.js sends).
    Returns a new `access_token` and `refresh_token`; Supabase rotates refresh
    tokens, so the client must store the new one. 401 if the refresh token is
    invalid, expired or already used.
    """
    return await auth_client.refresh_session(body.refresh_token)


@router.post(
    "/forgot-password",
    dependencies=[Depends(limit_by_ip("forgot-password", "RATE_LIMIT_RESET_IP"))],
)
async def forgot_password(body: ForgotPasswordRequest):
    """
    Request password reset email

    Body: `{"email": "..."}`. Always answers 200 with the same message, so the
    endpoint cannot be used to find out which emails are registered.
    The email links to PASSWORD_RESET_REDIRECT_URL when it is set.
    Rate limited per IP and per email: Supabase sends at most 30 auth emails
    an hour for the whole project, so a script must not be able to use them up.
    """
    enforce("forgot-password", f"email:{body.email.strip().lower()}", "RATE_LIMIT_RESET_EMAIL")
    await auth_client.send_password_reset(
        body.email, redirect_to=settings.PASSWORD_RESET_REDIRECT_URL or None
    )
    return {
        "message": "If an account exists for that email, a password reset link has been sent."
    }


@router.post(
    "/reset-password",
    dependencies=[Depends(limit_by_ip("reset-password", "RATE_LIMIT_RESET_CONFIRM_IP"))],
)
async def reset_password(body: ResetPasswordRequest):
    """
    Set a new password from a password reset link

    Body: `{"access_token": "...", "new_password": "..."}` (new: see the password rule in `NewPassword`).
    The reset email links to the web client's /reset-password page with a
    session token in the URL fragment; the page sends it here. Only a token
    from an emailed link is accepted (not one from a password login). Every
    session of the user is ended afterwards, so the user logs in again.

    401 if the link has expired or was already used, 400 if the token is not
    from a reset link or Supabase rejects the password.
    """
    await auth_client.complete_password_reset(body.access_token, body.new_password)
    return {"message": "Your password has been changed. Log in with your new password."}

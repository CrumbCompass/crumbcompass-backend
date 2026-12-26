"""
Pydantic schemas for User model
"""
from datetime import datetime
from typing import Annotated, Optional
from pydantic import AfterValidator, AliasChoices, AliasPath, BaseModel, EmailStr, Field, ConfigDict
from pydantic_core import PydanticCustomError

from app.schemas.review import BakeryReviewInDB, ProductReviewInDB
from app.utils.validators import PASSWORD_RULE, password_problem


def _check_new_password(value: str) -> str:
    problem = password_problem(value)
    if problem:
        # A custom error keeps the message clean (no "Value error, " prefix): the web shows it as is
        raise PydanticCustomError("weak_password", problem)
    return value


# Any password a user sets (sign-up, admin create, change, reset): the same rule as
# the live Supabase project, checked here so the user gets our message, not Supabase's.
NewPassword = Annotated[str, AfterValidator(_check_new_password), Field(description=f"New password: {PASSWORD_RULE}")]


class UserBase(BaseModel):
    """Base schema with common User fields"""

    username: str = Field(..., min_length=1, max_length=80, description="Username")
    email: EmailStr = Field(..., description="User email address")
    # The aliases read the model's snake_case columns (from_attributes); without
    # them every response said profilePicture 1 and isAdmin false.
    profilePicture: Optional[int] = Field(
        1, description="Profile picture ID",
        validation_alias=AliasChoices("profilePicture", "profile_picture"),
    )
    isAdmin: bool = Field(
        False, description="Admin flag",
        validation_alias=AliasChoices("isAdmin", "is_admin"),
    )


class UserCreate(BaseModel):
    """
    Schema for creating a new User (POST request)
    Includes password field (only for creation, never returned)
    """

    username: str = Field(..., min_length=1, max_length=80)
    email: EmailStr
    password: NewPassword
    profilePicture: Optional[int] = Field(1)


class AdminUserCreate(BaseModel):
    """
    Body for POST /users (admin only): create a user with a password, optionally an admin.
    username max 24 matches the `user.username` column.
    """

    username: str = Field(..., min_length=1, max_length=24)
    email: EmailStr
    password: NewPassword
    profilePicture: Optional[int] = Field(1, ge=1)
    isAdmin: bool = Field(False, description="Give the new user admin rights")

class UserLogin(BaseModel):
    """Schema for user login credentials"""
    email: EmailStr
    password: str


class PasswordChange(BaseModel):
    """Schema for changing a user's password"""
    current_password: str = Field(..., min_length=1)
    new_password: NewPassword


class AccountDelete(BaseModel):
    """Body for POST /users/{id}/delete-account"""
    current_password: str = Field(..., min_length=1)


class RefreshRequest(BaseModel):
    """Body for POST /auth/refresh"""
    refresh_token: str = Field(..., min_length=1)


class ForgotPasswordRequest(BaseModel):
    """Body for POST /auth/forgot-password"""
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    """Body for POST /auth/reset-password: the token from the reset link and the new password"""
    access_token: str = Field(..., min_length=1)
    new_password: NewPassword


class UserUpdate(BaseModel):
    """
    Schema for updating a User (PATCH request)
    All fields are optional to support partial updates
    Password is excluded from updates (use separate endpoint)
    """

    username: Optional[str] = Field(None, min_length=1, max_length=80)
    email: Optional[EmailStr] = None
    profilePicture: Optional[int] = None


class UserInDB(UserBase):
    """
    Schema for User as stored in database
    Includes database-generated fields, excludes password_hash
    """

    id: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class UserResponse(UserInDB):
    """
    Schema for User API responses
    Safe for public exposure (no sensitive data)
    """

    # Set only by PATCH /users/{id} when the user asked to change their own
    # email: Supabase has sent a confirmation link to this address, and `email`
    # stays the old one until it is used.
    pendingEmail: Optional[EmailStr] = Field(None, description="Email change waiting for confirmation")

    # Optional nested relationships (uncomment when schemas are ready)
    # bakery_reviews: Optional[List['BakeryReviewResponse']] = None
    # product_reviews: Optional[List['ProductReviewResponse']] = None

    model_config = ConfigDict(from_attributes=True)


class ExportedBakeryReview(BakeryReviewInDB):
    """One bakery review in the user's data export"""
    review: Optional[str] = None  # the column allows a score without words
    bakeryName: Optional[str] = Field(None, validation_alias=AliasPath("bakery", "name"))


class ExportedProductReview(ProductReviewInDB):
    """One product review in the user's data export"""
    review: Optional[str] = None
    productName: Optional[str] = Field(None, validation_alias=AliasPath("product", "name"))


class UserExport(BaseModel):
    """A user's own data, for GET /users/{id}/export: the profile and all reviews"""
    exportedAt: datetime
    profile: UserInDB
    bakeryReviews: list[ExportedBakeryReview]
    productReviews: list[ExportedProductReview]

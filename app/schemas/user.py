"""
Pydantic schemas for User model
"""
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, EmailStr, Field, ConfigDict


class UserBase(BaseModel):
    """Base schema with common User fields"""

    username: str = Field(..., min_length=1, max_length=80, description="Username")
    email: EmailStr = Field(..., description="User email address")
    profilePicture: Optional[int] = Field(1, description="Profile picture ID")
    isAdmin: bool = Field(False, description="Admin flag")


class UserCreate(BaseModel):
    """
    Schema for creating a new User (POST request)
    Includes password field (only for creation, never returned)
    """

    username: str = Field(..., min_length=1, max_length=80)
    email: EmailStr
    password: str = Field(..., min_length=8, description="User password (min 8 characters)")
    profilePicture: Optional[int] = Field(1)


class UserLogin(BaseModel):
    """Schema for user login credentials"""
    email: EmailStr
    password: str


class PasswordChange(BaseModel):
    """Schema for changing a user's password"""
    current_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=8)


class RefreshRequest(BaseModel):
    """Body for POST /auth/refresh"""
    refresh_token: str = Field(..., min_length=1)


class ForgotPasswordRequest(BaseModel):
    """Body for POST /auth/forgot-password"""
    email: EmailStr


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

    # Optional nested relationships (uncomment when schemas are ready)
    # bakery_reviews: Optional[List['BakeryReviewResponse']] = None
    # product_reviews: Optional[List['ProductReviewResponse']] = None

    model_config = ConfigDict(from_attributes=True)

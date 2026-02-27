"""
Validation utilities for CrumbCompass API

Provides reusable validation functions for common data types and business rules.
"""
import re
from typing import Tuple
from email_validator import validate_email as validate_email_address, EmailNotValidError


def validate_email(email: str) -> Tuple[bool, str]:
    """
    Validate email format and normalize it

    Args:
        email: Email address to validate

    Returns:
        Tuple of (is_valid, normalized_email_or_error_message)

    Examples:
        >>> validate_email("user@example.com")
        (True, "user@example.com")
        >>> validate_email("invalid-email")
        (False, "The email address is not valid...")
    """
    try:
        # Validate and normalize email
        valid_email = validate_email_address(email, check_deliverability=False)
        return True, valid_email.normalized
    except EmailNotValidError as e:
        return False, str(e)


def validate_zip_code(zip_code: str) -> Tuple[bool, str]:
    """
    Validate Danish zip code format (4 digits)

    Args:
        zip_code: Zip code to validate

    Returns:
        Tuple of (is_valid, zip_code_or_error_message)

    Examples:
        >>> validate_zip_code("2100")
        (True, "2100")
        >>> validate_zip_code("123")
        (False, "Zip code must be a 4-digit number")
    """
    if not zip_code:
        return False, "Zip code is required"

    pattern = r'^\d{4}$'
    if not re.match(pattern, zip_code):
        return False, "Zip code must be a 4-digit number"

    return True, zip_code


def validate_rating(rating: int, min_value: int = 1, max_value: int = 10) -> Tuple[bool, any]:
    """
    Validate rating value is within range

    Args:
        rating: Rating value to validate
        min_value: Minimum allowed rating (default: 1)
        max_value: Maximum allowed rating (default: 10)

    Returns:
        Tuple of (is_valid, rating_value_or_error_message)

    Examples:
        >>> validate_rating(5)
        (True, 5)
        >>> validate_rating(15)
        (False, "Rating must be between 1 and 10")
    """
    try:
        rating_val = int(rating)
        if rating_val < min_value or rating_val > max_value:
            return False, f"Rating must be between {min_value} and {max_value}"
        return True, rating_val
    except (ValueError, TypeError):
        return False, "Rating must be a number"


def validate_required_fields(data: dict, required_fields: list) -> Tuple[bool, str]:
    """
    Validate that all required fields are present in the data

    Args:
        data: Dictionary containing the data to validate
        required_fields: List of required field names

    Returns:
        Tuple of (is_valid, None_or_error_message)

    Examples:
        >>> validate_required_fields({"name": "Test", "email": "test@example.com"}, ["name", "email"])
        (True, None)
        >>> validate_required_fields({"name": "Test"}, ["name", "email"])
        (False, "Missing required fields: email")
    """
    missing_fields = []

    for field in required_fields:
        if field not in data or data[field] is None or data[field] == "":
            missing_fields.append(field)

    if missing_fields:
        return False, f"Missing required fields: {', '.join(missing_fields)}"

    return True, None


def validate_url(url: str, require_https: bool = False) -> Tuple[bool, str]:
    """
    Validate URL format

    Args:
        url: URL to validate
        require_https: Whether to require HTTPS protocol (default: False)

    Returns:
        Tuple of (is_valid, url_or_error_message)

    Examples:
        >>> validate_url("https://example.com")
        (True, "https://example.com")
        >>> validate_url("not-a-url")
        (False, "Invalid URL format")
    """
    if not url:
        return False, "URL is required"

    # Basic URL pattern
    if require_https:
        pattern = r'^https:\/\/'
    else:
        pattern = r'^https?:\/\/'

    # More comprehensive URL validation
    url_pattern = pattern + r'(www\.)?[-a-zA-Z0-9@:%._\+~#=]{1,256}\.[a-zA-Z0-9()]{1,6}\b([-a-zA-Z0-9()@:%_\+.~#?&\/\/=]*)'

    if not re.match(url_pattern, url):
        if require_https and url.startswith('http://'):
            return False, "URL must use HTTPS protocol"
        return False, "Invalid URL format"

    return True, url


def validate_phone_number(phone: str, country_code: str = "DK") -> Tuple[bool, str]:
    """
    Validate phone number format (Danish format by default)

    Args:
        phone: Phone number to validate
        country_code: Country code for validation (default: "DK" for Denmark)

    Returns:
        Tuple of (is_valid, phone_or_error_message)

    Examples:
        >>> validate_phone_number("+4512345678")
        (True, "+4512345678")
        >>> validate_phone_number("12345")
        (False, "Invalid Danish phone number format")
    """
    if not phone:
        return False, "Phone number is required"

    if country_code == "DK":
        # Danish phone numbers: +45 followed by 8 digits
        pattern = r'^\+45\d{8}$|^\d{8}$'
        if not re.match(pattern, phone):
            return False, "Invalid Danish phone number format. Use +4512345678 or 12345678"
    else:
        # Generic international format validation
        pattern = r'^\+?[1-9]\d{1,14}$'
        if not re.match(pattern, phone):
            return False, "Invalid phone number format"

    return True, phone


def validate_password_strength(password: str, min_length: int = 8) -> Tuple[bool, str]:
    """
    Validate password strength

    Args:
        password: Password to validate
        min_length: Minimum password length (default: 8)

    Returns:
        Tuple of (is_valid, None_or_error_message)

    Requirements:
    - Minimum length (default 8 characters)
    - At least one uppercase letter
    - At least one lowercase letter
    - At least one digit
    """
    if not password:
        return False, "Password is required"

    if len(password) < min_length:
        return False, f"Password must be at least {min_length} characters long"

    if not re.search(r'[A-Z]', password):
        return False, "Password must contain at least one uppercase letter"

    if not re.search(r'[a-z]', password):
        return False, "Password must contain at least one lowercase letter"

    if not re.search(r'\d', password):
        return False, "Password must contain at least one digit"

    return True, None

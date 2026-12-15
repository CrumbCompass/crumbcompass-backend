"""
Local review filter: runs on every review write, with no AI and no network call.

Catches the obvious cases (links, contact details, promo codes, slurs, keyboard
mashing) and holds them for an admin. Everything else is published at once;
the hourly AI check (app/services/ai_reviews.py) looks at it afterwards and
hides what this filter missed.

Kept deliberately small: a false positive only means an admin has to approve
the review, but every rule here runs on every review.
"""
from __future__ import annotations

import re
from typing import Optional

from app.core.config import settings

# A short built-in list of unambiguous slurs (English and Danish). Extend it per
# environment with MODERATION_BLOCKLIST (comma-separated) rather than here.
_BUILTIN_BLOCKLIST = (
    "nigger", "nigga", "faggot", "fagget", "kike", "spic", "chink", "tranny",
    "retard", "perker", "bøsserøv", "neger",
)

_LINK = re.compile(
    r"(https?://|www\.)\S+"
    r"|\b[\w-]+\.(com|dk|net|org|io|co|shop|store|info|biz|xyz|se|no|de|eu|uk|me|app|link|ly)\b(/\S*)?",
    re.IGNORECASE,
)
_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
# Danish numbers (8 digits, optionally +45 / 0045 and spaced in pairs or 4+4),
# and long international numbers.
_PHONE = re.compile(
    r"(?<![\d,.])(\+|00)?(45[\s-]?)?(\d{2}[\s-]?\d{2}[\s-]?\d{2}[\s-]?\d{2}|\d{4}[\s-]\d{4})(?![\d,.])"
    r"|(?<!\d)\+\d[\d\s-]{8,14}\d(?!\d)"
)
_PROMO = re.compile(
    r"\b(promo\s*code|discount\s*code|coupon|use\s+code|rabatkode|kuponkode|brug\s+koden)\b",
    re.IGNORECASE,
)
_REPEATED_CHAR = re.compile(r"(\S)\1{9,}")
_LONG_TOKEN = re.compile(r"\S{40,}")


def _blocklist() -> tuple[str, ...]:
    extra = tuple(w.strip().lower() for w in settings.MODERATION_BLOCKLIST.split(",") if w.strip())
    return _BUILTIN_BLOCKLIST + extra


def check_review_text(text: Optional[str]) -> Optional[str]:
    """Return why the text must be held for an admin, or None to publish it."""
    if not text:
        return None
    if _EMAIL.search(text):
        return "filter: contains an email address"
    if _LINK.search(text):
        return "filter: contains a link or web address"
    if _PHONE.search(text):
        return "filter: contains a phone number"
    if _PROMO.search(text):
        return "filter: mentions a promo code"
    lowered = text.lower()
    for word in _blocklist():
        if re.search(rf"(?<!\w){re.escape(word)}(?!\w)", lowered):
            return "filter: contains a blocked word"
    if _REPEATED_CHAR.search(text) or _LONG_TOKEN.search(text):
        return "filter: looks like gibberish"
    return None

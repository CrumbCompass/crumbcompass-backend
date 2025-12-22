"""
API Dependencies

This module provides common dependencies used across API endpoints.
"""
from typing import Generator
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user, get_current_active_user, get_current_admin_user


# Database dependency (re-export for convenience)
def get_database() -> Generator[Session, None, None]:
    """
    Get database session dependency.

    Usage:
        @router.get("/items")
        def get_items(db: Session = Depends(get_database)):
            return db.query(Item).all()
    """
    yield from get_db()


# Auth dependencies (re-export for convenience)
__all__ = [
    "get_database",
    "get_db",  # Direct import from database module
    "get_current_user",
    "get_current_active_user",
    "get_current_admin_user",
]

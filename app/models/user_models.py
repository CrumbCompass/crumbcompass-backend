from datetime import datetime, timedelta
from sqlalchemy import Column, Integer, String, Boolean, DateTime
from sqlalchemy.orm import relationship
from app.core.database import Base  # Fixed import statement
from passlib.hash import bcrypt as bcrypt_hasher

class User(Base):
    """User model with username and password"""
    __tablename__ = 'user'  # Keep the table name for compatibility
    
    id = Column(Integer, primary_key=True)
    username = Column(String(24), nullable=False, unique=True)
    email = Column(String(50), unique=True, nullable=False)
    password_hash = Column(String(128), nullable=False)
    profile_picture = Column(Integer, default=1, nullable=True)
    is_admin = Column(Boolean, default=False)
    # The login provider's user id (today Supabase Auth: auth.users.id, a UUID).
    # Neutral name so a provider move needs no rename. The profile is found by
    # this, not by email, so an email change at the provider can't orphan it (C-8). Filled
    # at sign-up/admin create, and on first sign-in for older profiles.
    auth_user_id = Column(String(36), unique=True, nullable=True)
    created_at = Column(DateTime, default=lambda: (datetime.utcnow() + timedelta(hours=2)))
    updated_at = Column(DateTime, 
                    default=lambda: (datetime.utcnow() + timedelta(hours=2)),
                    onupdate=lambda: (datetime.utcnow() + timedelta(hours=2)))
    
    # Relationships - update to work with ProductReview
    bakery_reviews = relationship('BakeryReview', back_populates='user', cascade='all, delete-orphan')
    product_reviews = relationship('ProductReview', back_populates='user', cascade='all, delete-orphan')
    
    # unique=True on the columns above already creates indexes in Postgres
    
    def __init__(self, username, email, password="", profile_picture=1, is_admin=False):
        self.username = username
        self.email = email
        # Only hash if a real password is provided (Supabase manages auth passwords)
        self.password_hash = bcrypt_hasher.hash(password) if password else ""
        self.profile_picture = profile_picture
        self.is_admin = is_admin
    
    # Password methods
    def set_password(self, password):
        """Hash and set the user password"""
        self.password_hash = bcrypt_hasher.hash(password)

    def check_password(self, password):
        """Verify password against stored hash"""
        return bcrypt_hasher.verify(password, self.password_hash)
    
    def __repr__(self):
        return f'<User {self.username}>'
    
    def to_json(self):
        """Convert to JSON serializable dictionary"""
        return {
            'id': self.id,
            'username': self.username,
            'email': self.email,
            'profilePicture': self.profile_picture,
            'isAdmin': self.is_admin,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }
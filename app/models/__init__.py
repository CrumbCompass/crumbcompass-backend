# models/__init__.py

# Do NOT create a new db instance here
# Instead, simply import models in the correct dependency order

# First import models without relationships to other models
from .user_models import User  # noqa: F401 - imported to register the tables
from .category_models import Category, Subcategory  # noqa: F401

# Then import models with relationships
from .bakery_models import Bakery  # noqa: F401
from .product_models import Product  # noqa: F401

# Finally import models with relationships to multiple models
from .review_models import BakeryReview, ProductReview, ReviewSummary  # noqa: F401
from .ai_models import AiUsage, AiBatch  # noqa: F401

# Define __all_models__ for Flask-Migrate
__all_models__ = [
    'User',
    'Category', 
    'Subcategory',
    'Bakery',
    'Product',
    'BakeryReview',
    'ProductReview',
    'ReviewSummary',
    'AiUsage',
    'AiBatch',
]
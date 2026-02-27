"""
Caching utilities for CrumbCompass API

Provides Redis-based caching with fallback to in-memory caching for development.
"""
import json
import hashlib
from typing import Optional, Callable, Any
from functools import wraps
import redis
from fastapi import Request

from app.core.config import settings


# ============================================================
# Cache Client Configuration
# ============================================================

class CacheClient:
    """
    Cache client with Redis backend and in-memory fallback

    Automatically falls back to in-memory caching if Redis is not available.
    """

    def __init__(self):
        self._redis_client: Optional[redis.Redis] = None
        self._memory_cache: dict = {}
        self._use_redis = False
        self._initialize_client()

    def _initialize_client(self):
        """Initialize Redis client or fallback to memory cache"""
        try:
            if settings.REDIS_URL:
                self._redis_client = redis.from_url(
                    settings.REDIS_URL,
                    encoding="utf-8",
                    decode_responses=True,
                    socket_connect_timeout=2,
                )
                # Test connection
                self._redis_client.ping()
                self._use_redis = True
                print("✅ Redis cache initialized successfully")
            else:
                print("⚠️  No REDIS_URL configured, using in-memory cache")
        except (redis.ConnectionError, redis.TimeoutError) as e:
            print(f"⚠️  Redis connection failed: {e}. Falling back to in-memory cache")
            self._use_redis = False

    def get(self, key: str) -> Optional[str]:
        """Get value from cache"""
        try:
            if self._use_redis and self._redis_client:
                return self._redis_client.get(key)
            else:
                return self._memory_cache.get(key)
        except Exception as e:
            print(f"Cache GET error for key {key}: {e}")
            return None

    def set(self, key: str, value: str, ttl: int = 300) -> bool:
        """
        Set value in cache with TTL (time to live)

        Args:
            key: Cache key
            value: Value to cache (string)
            ttl: Time to live in seconds (default: 300 = 5 minutes)

        Returns:
            True if successful, False otherwise
        """
        try:
            if self._use_redis and self._redis_client:
                return self._redis_client.setex(key, ttl, value)
            else:
                # For memory cache, we don't implement TTL expiry
                # (would require background task)
                self._memory_cache[key] = value
                return True
        except Exception as e:
            print(f"Cache SET error for key {key}: {e}")
            return False

    def delete(self, key: str) -> bool:
        """Delete key from cache"""
        try:
            if self._use_redis and self._redis_client:
                return bool(self._redis_client.delete(key))
            else:
                if key in self._memory_cache:
                    del self._memory_cache[key]
                    return True
                return False
        except Exception as e:
            print(f"Cache DELETE error for key {key}: {e}")
            return False

    def delete_pattern(self, pattern: str) -> int:
        """
        Delete all keys matching pattern

        Args:
            pattern: Pattern to match (e.g., "bakery:*")

        Returns:
            Number of keys deleted
        """
        try:
            if self._use_redis and self._redis_client:
                keys = self._redis_client.keys(pattern)
                if keys:
                    return self._redis_client.delete(*keys)
                return 0
            else:
                # For memory cache, implement simple pattern matching
                matching_keys = [k for k in self._memory_cache.keys() if self._matches_pattern(k, pattern)]
                for key in matching_keys:
                    del self._memory_cache[key]
                return len(matching_keys)
        except Exception as e:
            print(f"Cache DELETE_PATTERN error for pattern {pattern}: {e}")
            return 0

    def clear_all(self) -> bool:
        """Clear entire cache"""
        try:
            if self._use_redis and self._redis_client:
                self._redis_client.flushdb()
                return True
            else:
                self._memory_cache.clear()
                return True
        except Exception as e:
            print(f"Cache CLEAR_ALL error: {e}")
            return False

    @staticmethod
    def _matches_pattern(key: str, pattern: str) -> bool:
        """Simple pattern matching for memory cache (supports * wildcard)"""
        if '*' not in pattern:
            return key == pattern

        # Convert pattern to regex-like matching
        pattern_parts = pattern.split('*')
        if not key.startswith(pattern_parts[0]):
            return False
        if pattern_parts[-1] and not key.endswith(pattern_parts[-1]):
            return False
        return True


# Initialize global cache client
cache = CacheClient()


# ============================================================
# Cache Key Generation
# ============================================================

def generate_cache_key(prefix: str, **kwargs) -> str:
    """
    Generate a cache key from prefix and arguments

    Args:
        prefix: Key prefix (e.g., "bakery", "product")
        **kwargs: Additional parameters to include in key

    Returns:
        Generated cache key

    Examples:
        >>> generate_cache_key("bakery", id=123)
        "bakery:id=123"
        >>> generate_cache_key("products", category=5, limit=10)
        "products:category=5:limit=10"
    """
    if not kwargs:
        return prefix

    # Sort kwargs for consistent key generation
    sorted_params = sorted(kwargs.items())
    param_str = ":".join(f"{k}={v}" for k, v in sorted_params)
    return f"{prefix}:{param_str}"


def generate_request_cache_key(request: Request, prefix: str = "endpoint") -> str:
    """
    Generate cache key from FastAPI request

    Includes path, query parameters, and method.

    Args:
        request: FastAPI Request object
        prefix: Key prefix (default: "endpoint")

    Returns:
        Generated cache key
    """
    # Get query parameters as sorted dict
    query_params = dict(sorted(request.query_params.items()))

    # Create hash of query params to keep key length manageable
    if query_params:
        params_str = json.dumps(query_params, sort_keys=True)
        params_hash = hashlib.md5(params_str.encode()).hexdigest()
        return f"{prefix}:{request.method}:{request.url.path}:{params_hash}"

    return f"{prefix}:{request.method}:{request.url.path}"


# ============================================================
# Cache Decorators
# ============================================================

def cached(ttl: int = 300, key_prefix: Optional[str] = None):
    """
    Cache decorator for functions

    Args:
        ttl: Time to live in seconds (default: 300 = 5 minutes)
        key_prefix: Custom key prefix (default: function name)

    Usage:
        @cached(ttl=60, key_prefix="top_bakeries")
        def get_top_bakeries(limit: int = 10):
            # Expensive operation
            return results
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            # Generate cache key
            prefix = key_prefix or func.__name__

            # Create key from function arguments
            cache_key = generate_cache_key(
                prefix,
                args=str(args) if args else None,
                kwargs=str(kwargs) if kwargs else None
            )

            # Try to get from cache
            cached_value = cache.get(cache_key)
            if cached_value is not None:
                try:
                    return json.loads(cached_value)
                except json.JSONDecodeError:
                    return cached_value

            # Execute function and cache result
            result = func(*args, **kwargs)

            # Cache the result
            try:
                cache_value = json.dumps(result) if not isinstance(result, str) else result
                cache.set(cache_key, cache_value, ttl=ttl)
            except (TypeError, json.JSONEncodeError):
                # If result is not JSON serializable, don't cache
                pass

            return result

        # Add cache invalidation method
        wrapper.invalidate_cache = lambda: cache.delete_pattern(f"{key_prefix or func.__name__}:*")

        return wrapper
    return decorator


def cache_endpoint(ttl: int = 300):
    """
    Cache decorator specifically for FastAPI endpoints

    Automatically generates cache key from request path and query parameters.

    Args:
        ttl: Time to live in seconds (default: 300 = 5 minutes)

    Usage:
        @router.get("/bakeries")
        @cache_endpoint(ttl=60)
        async def get_bakeries(request: Request, db: Session = Depends(get_db)):
            ...
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            # Find Request object in kwargs
            request = kwargs.get('request')
            if not request:
                # If no request, just execute function
                return await func(*args, **kwargs)

            # Generate cache key from request
            cache_key = generate_request_cache_key(request, prefix="endpoint")

            # Try to get from cache
            cached_value = cache.get(cache_key)
            if cached_value is not None:
                try:
                    return json.loads(cached_value)
                except json.JSONDecodeError:
                    return cached_value

            # Execute function and cache result
            result = await func(*args, **kwargs)

            # Cache the result
            try:
                cache_value = json.dumps(result) if not isinstance(result, str) else result
                cache.set(cache_key, cache_value, ttl=ttl)
            except (TypeError, json.JSONEncodeError):
                # If result is not JSON serializable, don't cache
                pass

            return result

        return wrapper
    return decorator


# ============================================================
# Cache Invalidation Utilities
# ============================================================

def invalidate_model_cache(model_name: str) -> int:
    """
    Invalidate all cache entries related to a specific model

    Args:
        model_name: Model name (e.g., "bakery", "product")

    Returns:
        Number of keys deleted

    Usage:
        # After updating a bakery
        invalidate_model_cache("bakery")
    """
    return cache.delete_pattern(f"{model_name.lower()}:*")


def invalidate_endpoint_cache(path: str) -> int:
    """
    Invalidate cache for specific endpoint path

    Args:
        path: Endpoint path (e.g., "/bakeries")

    Returns:
        Number of keys deleted
    """
    return cache.delete_pattern(f"endpoint:*:{path}:*")


# ============================================================
# Health Check
# ============================================================

def get_cache_status() -> dict:
    """
    Get cache system status

    Returns:
        Dictionary with cache status information
    """
    return {
        "backend": "redis" if cache._use_redis else "memory",
        "connected": cache._use_redis and cache._redis_client is not None,
        "redis_url": settings.REDIS_URL if hasattr(settings, 'REDIS_URL') else None,
    }

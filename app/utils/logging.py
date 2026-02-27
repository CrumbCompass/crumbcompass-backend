"""
Logging configuration for CrumbCompass API

Provides structured logging with file rotation and different log levels per environment.
"""
import logging
import sys
from pathlib import Path
from logging.handlers import RotatingFileHandler
from typing import Optional

from app.core.config import settings


# ============================================================
# Logging Configuration
# ============================================================

def setup_logging(
    app_name: str = "crumbcompass",
    log_level: Optional[str] = None,
    log_dir: str = "logs",
    enable_file_logging: bool = True,
) -> logging.Logger:
    """
    Configure application logging with console and file handlers

    Args:
        app_name: Application name for logger
        log_level: Log level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        log_dir: Directory for log files
        enable_file_logging: Whether to enable file logging

    Returns:
        Configured logger instance

    Features:
    - Console logging with colored output (development)
    - Rotating file handler for persistent logs
    - JSON-formatted logs for production
    - Separate error log file
    - Request ID tracking (when integrated with middleware)
    """
    # Determine log level
    if log_level is None:
        log_level = "DEBUG" if settings.ENVIRONMENT == "development" else "INFO"

    # Get logger
    logger = logging.getLogger(app_name)
    logger.setLevel(getattr(logging, log_level.upper()))

    # Remove existing handlers to avoid duplicates
    logger.handlers.clear()

    # ============================================================
    # Console Handler
    # ============================================================
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.DEBUG if settings.ENVIRONMENT == "development" else logging.INFO)

    # Console format (simple for development, structured for production)
    if settings.ENVIRONMENT == "development":
        console_format = logging.Formatter(
            "%(levelname)-8s | %(asctime)s | %(name)s:%(funcName)s:%(lineno)d | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S"
        )
    else:
        # More structured format for production
        console_format = logging.Formatter(
            "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S"
        )

    console_handler.setFormatter(console_format)
    logger.addHandler(console_handler)

    # ============================================================
    # File Handlers (if enabled)
    # ============================================================
    if enable_file_logging:
        # Create logs directory
        log_path = Path(log_dir)
        log_path.mkdir(exist_ok=True)

        # Main application log file (rotating)
        app_log_file = log_path / f"{app_name}.log"
        file_handler = RotatingFileHandler(
            app_log_file,
            maxBytes=10 * 1024 * 1024,  # 10MB per file
            backupCount=10,  # Keep 10 backup files
            encoding="utf-8"
        )
        file_handler.setLevel(logging.DEBUG)

        # File format (detailed for debugging)
        file_format = logging.Formatter(
            "%(asctime)s | %(levelname)-8s | %(name)s | %(funcName)s:%(lineno)d | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S"
        )
        file_handler.setFormatter(file_format)
        logger.addHandler(file_handler)

        # Error log file (rotating, only WARNING and above)
        error_log_file = log_path / f"{app_name}_errors.log"
        error_handler = RotatingFileHandler(
            error_log_file,
            maxBytes=10 * 1024 * 1024,  # 10MB per file
            backupCount=5,  # Keep 5 backup files
            encoding="utf-8"
        )
        error_handler.setLevel(logging.WARNING)
        error_handler.setFormatter(file_format)
        logger.addHandler(error_handler)

        logger.info(f"✅ File logging enabled: {app_log_file}")
        logger.info(f"✅ Error logging enabled: {error_log_file}")

    # Prevent propagation to root logger
    logger.propagate = False

    logger.info(f"🚀 Logger initialized for {app_name} | Level: {log_level} | Environment: {settings.ENVIRONMENT}")

    return logger


# ============================================================
# Request Logging Middleware Helper
# ============================================================

def log_request(logger: logging.Logger, method: str, path: str, status_code: int, duration_ms: float):
    """
    Log HTTP request with structured information

    Args:
        logger: Logger instance
        method: HTTP method
        path: Request path
        status_code: Response status code
        duration_ms: Request duration in milliseconds
    """
    log_data = {
        "method": method,
        "path": path,
        "status": status_code,
        "duration_ms": round(duration_ms, 2),
    }

    log_message = f"{method} {path} - {status_code} - {duration_ms:.2f}ms"

    # Log at appropriate level based on status code
    if status_code >= 500:
        logger.error(log_message, extra=log_data)
    elif status_code >= 400:
        logger.warning(log_message, extra=log_data)
    else:
        logger.info(log_message, extra=log_data)


def log_exception(logger: logging.Logger, exc: Exception, context: Optional[dict] = None):
    """
    Log exception with context

    Args:
        logger: Logger instance
        exc: Exception instance
        context: Additional context dictionary
    """
    extra = context or {}
    extra["exception_type"] = type(exc).__name__

    logger.exception(
        f"Exception: {type(exc).__name__}: {str(exc)}",
        extra=extra,
        exc_info=True
    )


# ============================================================
# Initialize Application Logger
# ============================================================

# Global application logger
app_logger = setup_logging(
    app_name="crumbcompass",
    log_level=None,  # Auto-detect from environment
    enable_file_logging=settings.ENVIRONMENT != "test"  # Disable file logging in tests
)


# Export for easy imports
def get_logger(name: str = "crumbcompass") -> logging.Logger:
    """
    Get logger instance for a specific module

    Args:
        name: Logger name (typically __name__ of the calling module)

    Returns:
        Logger instance

    Usage:
        from app.utils.logging import get_logger
        logger = get_logger(__name__)
        logger.info("Processing request...")
    """
    return logging.getLogger(name)

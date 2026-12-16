# Backend Dockerfile for CrumbCompass FastAPI Application
# Multi-stage build for smaller production images

# ============================================
# Stage 1: Builder - Install dependencies
# ============================================
FROM python:3.11-slim AS builder

WORKDIR /app

# Install system dependencies needed for Python packages
RUN apt-get update && apt-get install -y \
    gcc \
    postgresql-client \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements and install Python dependencies
# Install into a venv outside /root, so the non-root runtime user can read it
RUN python -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH
# The venv's own pip/setuptools/wheel lag behind and carry advisories (CI image scan)
RUN pip install --no-cache-dir --upgrade pip setuptools wheel
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# ============================================
# Stage 2: Runtime - Minimal production image
# ============================================
FROM python:3.11-slim

WORKDIR /app

# Install only runtime dependencies, plus Debian security updates the base image
# doesn't have yet (the CI image scan fails on fixable high/critical CVEs).
# CI passes today's date as SECURITY_REFRESH, so this layer is rebuilt at least
# daily instead of coming from the build cache with yesterday's packages.
ARG SECURITY_REFRESH=none
RUN echo "security refresh: $SECURITY_REFRESH" && apt-get update && apt-get upgrade -y && apt-get install -y \
    libpq5 \
    curl \
    && rm -rf /var/lib/apt/lists/*
# Same for the base image's own pip/setuptools/wheel
RUN pip install --no-cache-dir --upgrade pip setuptools wheel

# Copy the venv from the builder stage. It used to be pip --user in /root/.local,
# which appuser can't read: `alembic`/`uvicorn` failed with "Permission denied".
COPY --from=builder /opt/venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH

# Copy application code
COPY ./app ./app
# Migrations, so a release step can run `alembic upgrade head` from this image (I-2)
COPY ./alembic.ini ./alembic.ini
COPY ./alembic ./alembic
COPY ./scripts/start.sh ./start.sh

# Create non-root user for security
RUN useradd -m -u 1000 appuser && chown -R appuser:appuser /app
USER appuser

# Expose port
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD curl -f "http://localhost:${PORT:-8000}/health" || exit 1

# Run the application: uvicorn on $PORT (default 8000), optional migrations first.
# See scripts/start.sh for PORT, WEB_CONCURRENCY and RUN_MIGRATIONS_ON_START.
CMD ["./start.sh"]

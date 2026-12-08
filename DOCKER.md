# Docker Guide - CrumbCompass Backend

Complete Docker setup for the FastAPI backend service.

## Quick Start

```bash
# Development mode (with hot-reload)
docker-compose up

# Production mode
docker-compose -f docker-compose.prod.yml up -d

# Stop services
docker-compose down
```

## Files Overview

- `Dockerfile` - Production image (multi-stage, optimized)
- `Dockerfile.dev` - Development image (with hot-reload)
- `docker-compose.yml` - Development orchestration
- `.dockerignore` - Files excluded from Docker context

## Development Setup

### 1. Configure Environment

```bash
# Copy environment template (already exists in repo)
# Edit .env with your Supabase credentials
nano .env
```

Required variables in `.env`:
- `DATABASE_URL` - Supabase PostgreSQL connection string
- `SUPABASE_URL` - Your Supabase project URL
- `SUPABASE_KEY` - Supabase publishable key (`sb_publishable_...`)
- `SECRET_KEY` - Random secret for JWT signing

### 2. Build and Run

```bash
# Build images
docker-compose build

# Start services (backend + Redis)
docker-compose up

# Run in background
docker-compose up -d

# View logs
docker-compose logs -f backend
```

### 3. Access Services

- **API Documentation**: http://localhost:8000/docs
- **API Root**: http://localhost:8000/api/v1/
- **Redis**: localhost:6379

## Production Deployment

### Build Production Image

```bash
# Build optimized production image
docker build -t crumbcompass-backend:latest .

# Or use docker-compose
docker-compose -f docker-compose.prod.yml build
```

### Run Production Container

```bash
# Using docker-compose (recommended)
docker-compose -f docker-compose.prod.yml up -d

# Or using docker run
docker run -d \
  --name crumbcompass-backend \
  -p 8000:8000 \
  --env-file .env \
  crumbcompass-backend:latest
```

## Docker Commands Cheat Sheet

```bash
# Build
docker-compose build                    # Build all services
docker-compose build --no-cache         # Clean build

# Start/Stop
docker-compose up                       # Start and show logs
docker-compose up -d                    # Start in background
docker-compose down                     # Stop and remove containers
docker-compose restart backend          # Restart backend only

# Logs
docker-compose logs -f                  # Follow all logs
docker-compose logs -f backend          # Follow backend logs only
docker-compose logs --tail=100 backend  # Last 100 lines

# Execute Commands
docker-compose exec backend bash        # Open shell in backend container
docker-compose exec backend python -m pytest  # Run tests
docker-compose exec redis redis-cli     # Open Redis CLI

# Clean Up
docker-compose down -v                  # Remove containers and volumes
docker system prune -a                  # Clean all unused Docker resources
```

## Services

### Backend Service

- **Image**: Python 3.11 slim
- **Port**: 8000
- **Hot-reload**: Enabled in development
- **Workers**: 4 (production), 1 (development)
- **Volumes**: Source code mounted for development

### Redis Service

- **Image**: Redis 7 Alpine
- **Port**: 6379
- **Persistence**: Appendonly file (AOF)
- **Max Memory**: 256MB (dev), 512MB (prod)
- **Eviction Policy**: allkeys-lru

## Environment Variables

See `.env.example` for all available variables.

**Required**:
- `DATABASE_URL` - PostgreSQL connection
- `SUPABASE_URL` - Supabase project URL
- `SUPABASE_KEY` - Supabase publishable key (`sb_publishable_...`)

**Optional**:
- `REDIS_URL` - Redis connection (defaults to redis://redis:6379/0)
- `SECRET_KEY` - JWT secret (auto-generated if missing)
- `BACKEND_CORS_ORIGINS` - Allowed CORS origins (JSON array)

## Networking

All services run on the `crumbcompass-network` bridge network.

**Service Names** (use these for inter-service communication):
- `backend` - FastAPI backend (port 8000)
- `redis` - Redis cache (port 6379)

Example: Frontend can access backend at `http://backend:8000`

## Volumes

### Named Volumes

- `redis-data` - Persists Redis data across restarts
- `backend-cache` - Python package cache for faster rebuilds

### Bind Mounts (Development)

- `./app` → `/app/app` - Source code (enables hot-reload)

## Health Checks

### Backend Health Check

```bash
# Check if backend is healthy
docker-compose ps

# Manual health check
curl http://localhost:8000/docs

# Inside container
docker-compose exec backend curl -f http://localhost:8000/docs
```

### Redis Health Check

```bash
# Check Redis
docker-compose exec redis redis-cli ping
# Should return: PONG
```

## Troubleshooting

### Backend Won't Start

```bash
# Check logs
docker-compose logs backend

# Common issues:
# 1. Database connection - verify DATABASE_URL in .env
# 2. Port conflict - ensure port 8000 is free
lsof -i:8000

# 3. Build cache - rebuild without cache
docker-compose build --no-cache
```

### Redis Connection Errors

```bash
# Verify Redis is running
docker-compose ps redis

# Check Redis logs
docker-compose logs redis

# Test connection
docker-compose exec backend python -c "import redis; r=redis.Redis(host='redis'); print(r.ping())"
```

### Hot-Reload Not Working

```bash
# Ensure volume is mounted correctly
docker-compose exec backend ls -la /app/app

# Restart with fresh build
docker-compose down
docker-compose build --no-cache
docker-compose up
```

## Database Migrations

```bash
# Create new migration
docker-compose exec backend alembic revision --autogenerate -m "description"

# Apply migrations
docker-compose exec backend alembic upgrade head

# Rollback migration
docker-compose exec backend alembic downgrade -1
```

## Running Tests

```bash
# Run all tests
docker-compose exec backend pytest

# Run with coverage
docker-compose exec backend pytest --cov=app --cov-report=html

# Run specific test file
docker-compose exec backend pytest tests/test_auth.py -v
```

## Performance Optimization

### Production Best Practices

1. **Use production Dockerfile** - Multi-stage build reduces image size
2. **Set worker count** - Match your CPU cores
3. **Configure resource limits** - Prevent resource exhaustion
4. **Enable Redis persistence** - Use AOF for durability
5. **Monitor health checks** - Set up alerting

### Resource Limits

Add to docker-compose.yml:

```yaml
services:
  backend:
    deploy:
      resources:
        limits:
          cpus: '2'
          memory: 2G
        reservations:
          cpus: '1'
          memory: 512M
```

## Security

### Production Security Checklist

- [ ] Use production `SECRET_KEY` (not dev default)
- [ ] Update `BACKEND_CORS_ORIGINS` with actual frontend URLs
- [ ] Don't expose Redis port publicly
- [ ] Run container as non-root user (already configured)
- [ ] Keep base images updated
- [ ] Scan images for vulnerabilities: `docker scan crumbcompass-backend`

## CI/CD Integration

### GitHub Actions Example

```yaml
- name: Build Docker image
  run: docker build -t crumbcompass-backend:${{ github.sha }} .

- name: Run tests
  run: |
    docker-compose up -d
    docker-compose exec -T backend pytest
    docker-compose down
```

## Support

- **Documentation**: [README-FASTAPI.md](README-FASTAPI.md)
- **Issues**: Report Docker-related issues in GitHub Issues
- **Logs**: Always check `docker-compose logs` first

---

**Last Updated**: 2025-12-25
**Docker Version**: 20.10+
**Docker Compose Version**: 2.0+

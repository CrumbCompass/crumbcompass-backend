#!/bin/sh
# Container entrypoint (Dockerfile CMD). Used locally, in Docker Compose and on Render.
#   PORT                    port to listen on (Render sets it; default 8000)
#   WEB_CONCURRENCY         uvicorn worker count (default 4; use 1 on 512 MB instances)
#   RUN_MIGRATIONS_ON_START "1" runs `alembic upgrade head` before the app starts.
#                           For hosts without a pre-deploy step (Render free plan).
#                           With a pre-deploy step, leave it unset and run
#                           `alembic upgrade head` there instead.
set -e

if [ "$RUN_MIGRATIONS_ON_START" = "1" ]; then
    echo "Running alembic upgrade head"
    alembic upgrade head
fi

exec uvicorn app.main:app \
    --host 0.0.0.0 \
    --port "${PORT:-8000}" \
    --workers "${WEB_CONCURRENCY:-4}" \
    --proxy-headers \
    --forwarded-allow-ips "*" \
    --log-level info

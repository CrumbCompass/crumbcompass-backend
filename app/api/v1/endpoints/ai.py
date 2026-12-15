"""
Scheduled AI jobs and their usage (STATUS A-5).

POST /ai/jobs/hourly and /ai/jobs/daily are called by the GitHub Actions
workflow .github/workflows/ai-jobs.yml with the X-Job-Token header (setting
AI_JOBS_TOKEN). A logged-in admin can call them too. GET /ai/usage is admin only.
"""
import hmac
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.core.config import settings
from app.core.security import get_current_admin_user, get_current_user_optional
from app.models.ai_models import AiUsage
from app.models.user_models import User
from app.services.ai_reviews import run_daily_job, run_hourly_job

router = APIRouter()


def require_job_caller(
    x_job_token: Optional[str] = Header(default=None),
    current_user: Optional[User] = Depends(get_current_user_optional),
) -> None:
    """The scheduler (shared token) or a logged-in admin."""
    if x_job_token and settings.AI_JOBS_TOKEN and hmac.compare_digest(
        x_job_token.encode(), settings.AI_JOBS_TOKEN.encode()
    ):
        return
    if current_user is not None and current_user.is_admin:
        return
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not allowed to run AI jobs")


@router.post("/jobs/hourly", dependencies=[Depends(require_job_caller)])
def hourly_ai_job(db: Session = Depends(get_db)):
    """AI-check the reviews published since the last run (hiding flagged ones), and store finished summary batches."""
    return run_hourly_job(db)


@router.post("/jobs/daily", dependencies=[Depends(require_job_caller)])
def daily_ai_job(db: Session = Depends(get_db)):
    """Submit a Message Batches API batch for every bakery and product whose approved reviews changed."""
    return run_daily_job(db)


@router.get("/usage")
def ai_usage(
    days: int = Query(30, ge=1, le=366),
    db: Session = Depends(get_db),
    admin: User = Depends(get_current_admin_user),
):
    """Admin: AI token usage and estimated cost (USD) over the last `days` days, per job and per day."""
    since = datetime.utcnow() - timedelta(days=days)
    totals = (
        func.count(AiUsage.id),
        func.coalesce(func.sum(AiUsage.requests), 0),
        func.coalesce(func.sum(AiUsage.input_tokens), 0),
        func.coalesce(func.sum(AiUsage.output_tokens), 0),
        func.coalesce(func.sum(AiUsage.cost_usd), 0),
    )

    def row(r, **extra):
        return {
            **extra,
            "runs": int(r[0]),
            "requests": int(r[1]),
            "inputTokens": int(r[2]),
            "outputTokens": int(r[3]),
            "costUsd": round(float(r[4]), 6),
        }

    base = db.query(*totals).filter(AiUsage.created_at >= since)
    by_job = (
        db.query(AiUsage.job, *totals).filter(AiUsage.created_at >= since).group_by(AiUsage.job).order_by(AiUsage.job)
    )
    day = func.date(AiUsage.created_at)
    by_day = db.query(day, *totals).filter(AiUsage.created_at >= since).group_by(day).order_by(day)
    return {
        "since": since,
        "total": row(base.one()),
        "byJob": [row(r[1:], job=r[0]) for r in by_job.all()],
        "byDay": [row(r[1:], date=str(r[0])) for r in by_day.all()],
    }

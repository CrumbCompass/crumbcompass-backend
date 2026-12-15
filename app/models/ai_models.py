"""Bookkeeping for the scheduled AI jobs: token usage per run, and summary batches in flight."""
from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, Index, Integer, Numeric, String, Text

from app.core.database import Base


class AiUsage(Base):
    """Tokens and estimated cost of one AI job run (one row per job and model).

    Read through GET /api/v1/ai/usage. The cost is an estimate from the list
    prices in app/services/ai_usage.py; the Anthropic Console has the bill.
    """
    __tablename__ = 'ai_usage'

    id = Column(Integer, primary_key=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    job = Column(String(32), nullable=False)  # 'moderation' | 'summaries'
    model = Column(String(64), nullable=False)
    batch = Column(Boolean, nullable=False, default=False)  # Message Batches API (half price)
    requests = Column(Integer, nullable=False, default=0)
    input_tokens = Column(Integer, nullable=False, default=0)
    output_tokens = Column(Integer, nullable=False, default=0)
    cache_read_tokens = Column(Integer, nullable=False, default=0)
    cache_write_tokens = Column(Integer, nullable=False, default=0)
    cost_usd = Column(Numeric(12, 6), nullable=False, default=0)

    __table_args__ = (Index('idx_ai_usage_created_at', 'created_at'),)


class AiBatch(Base):
    """A Message Batches API batch the daily summary job submitted.

    requests holds, per custom_id, the source hash and review count the
    request was built from, so results can be stored without recomputing.
    """
    __tablename__ = 'ai_batch'

    id = Column(Integer, primary_key=True)
    batch_id = Column(String(128), nullable=False, unique=True)
    purpose = Column(String(32), nullable=False)  # 'summaries'
    model = Column(String(64), nullable=False)
    status = Column(String(16), nullable=False, default='in_progress')  # 'in_progress' | 'ended'
    requests = Column(Text, nullable=False)  # JSON
    submitted_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    ended_at = Column(DateTime, nullable=True)

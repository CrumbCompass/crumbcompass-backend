"""
Token usage and estimated cost of the AI jobs.

Every job run adds one ai_usage row per model it called, and logs the same
numbers, so GET /api/v1/ai/usage (and the Render logs) show what AI costs
without opening the Anthropic Console.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Optional

from sqlalchemy.orm import Session

from app.models.ai_models import AiUsage
from app.utils.logging import get_logger

logger = get_logger(__name__)

# List prices in USD per million tokens (input, output), checked 2026-12-15.
# Claude Haiku 5.5 costs more for prompts over 100K tokens; ours are far below that.
# Cache reads cost 0.1x input and 5-minute cache writes 1.25x input; the
# Message Batches API halves everything.
PRICES_PER_MTOK: dict[str, tuple[Decimal, Decimal]] = {
    "claude-haiku-5-5": (Decimal("0.10"), Decimal("0.50")),
}


@dataclass
class UsageTally:
    """Accumulates response.usage over the requests of one job run."""

    job: str
    model: str
    batch: bool = False
    requests: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0

    def add(self, usage) -> None:
        """Add one response's usage (anthropic.types.Usage, or None)."""
        self.requests += 1
        if usage is None:
            return
        self.input_tokens += usage.input_tokens or 0
        self.output_tokens += usage.output_tokens or 0
        self.cache_read_tokens += getattr(usage, "cache_read_input_tokens", None) or 0
        self.cache_write_tokens += getattr(usage, "cache_creation_input_tokens", None) or 0

    def cost_usd(self) -> Optional[Decimal]:
        prices = PRICES_PER_MTOK.get(self.model)
        if prices is None:
            return None
        price_in, price_out = prices
        cost = (
            Decimal(self.input_tokens) * price_in
            + Decimal(self.cache_read_tokens) * price_in * Decimal("0.1")
            + Decimal(self.cache_write_tokens) * price_in * Decimal("1.25")
            + Decimal(self.output_tokens) * price_out
        ) / Decimal(1_000_000)
        if self.batch:
            cost /= 2
        return cost.quantize(Decimal("0.000001"))

    def as_dict(self) -> dict:
        cost = self.cost_usd()
        return {
            "job": self.job,
            "model": self.model,
            "batch": self.batch,
            "requests": self.requests,
            "inputTokens": self.input_tokens,
            "outputTokens": self.output_tokens,
            "cacheReadTokens": self.cache_read_tokens,
            "cacheWriteTokens": self.cache_write_tokens,
            "costUsd": float(cost) if cost is not None else None,
        }

    def save(self, db: Session) -> None:
        """Store and log the tally. Does nothing when no request was made."""
        if self.requests == 0:
            return
        cost = self.cost_usd()
        if cost is None:
            logger.warning("No price for model %s; ai_usage cost recorded as 0", self.model)
        db.add(AiUsage(
            job=self.job,
            model=self.model,
            batch=self.batch,
            requests=self.requests,
            input_tokens=self.input_tokens,
            output_tokens=self.output_tokens,
            cache_read_tokens=self.cache_read_tokens,
            cache_write_tokens=self.cache_write_tokens,
            cost_usd=cost or Decimal(0),
        ))
        db.commit()
        logger.info(
            "AI usage: job=%s model=%s batch=%s requests=%d input=%d output=%d cost_usd=%s",
            self.job, self.model, self.batch, self.requests, self.input_tokens, self.output_tokens, cost,
        )

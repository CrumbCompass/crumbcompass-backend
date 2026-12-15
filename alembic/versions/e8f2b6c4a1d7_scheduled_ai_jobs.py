"""Scheduled AI moderation and summaries: ai_checked_at, ai_usage, ai_batch

Revision ID: e8f2b6c4a1d7
Revises: d5e1f7a3b9c2
Create Date: 2026-12-15

- bakery_review / product_review: ai_checked_at (nullable). Existing rows are
  backfilled with the current time: they were already moderated inline when
  they were written, so the first hourly run does not send them again.
- New table ai_usage: tokens and estimated cost per AI job run.
- New table ai_batch: Message Batches API batches in flight (daily summaries).
  Both new tables get row level security and the service_role_all policy on
  PostgreSQL, like every other table.

Additive and safe on live data: one nullable column and two new empty tables.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e8f2b6c4a1d7"
down_revision: Union[str, None] = "d5e1f7a3b9c2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _enable_rls(table: str) -> None:
    op.execute(f'ALTER TABLE public."{table}" ENABLE ROW LEVEL SECURITY')
    op.execute(
        f"""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role') THEN
                CREATE POLICY service_role_all ON public."{table}"
                    AS PERMISSIVE FOR ALL TO service_role USING (true) WITH CHECK (true);
            END IF;
        END
        $$;
        """
    )


def upgrade() -> None:
    for table in ("bakery_review", "product_review"):
        with op.batch_alter_table(table) as batch:
            batch.add_column(sa.Column("ai_checked_at", sa.DateTime(), nullable=True))
        op.execute(f"UPDATE {table} SET ai_checked_at = CURRENT_TIMESTAMP")

    op.create_table(
        "ai_usage",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("job", sa.String(length=32), nullable=False),
        sa.Column("model", sa.String(length=64), nullable=False),
        sa.Column("batch", sa.Boolean(), nullable=False),
        sa.Column("requests", sa.Integer(), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("cache_read_tokens", sa.Integer(), nullable=False),
        sa.Column("cache_write_tokens", sa.Integer(), nullable=False),
        sa.Column("cost_usd", sa.Numeric(precision=12, scale=6), nullable=False),
        sa.PrimaryKeyConstraint("id", name="ai_usage_pkey"),
    )
    op.create_index("idx_ai_usage_created_at", "ai_usage", ["created_at"])

    op.create_table(
        "ai_batch",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("batch_id", sa.String(length=128), nullable=False),
        sa.Column("purpose", sa.String(length=32), nullable=False),
        sa.Column("model", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("requests", sa.Text(), nullable=False),
        sa.Column("submitted_at", sa.DateTime(), nullable=False),
        sa.Column("ended_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id", name="ai_batch_pkey"),
        sa.UniqueConstraint("batch_id", name="ai_batch_batch_id_key"),
    )

    if op.get_bind().dialect.name == "postgresql":
        _enable_rls("ai_usage")
        _enable_rls("ai_batch")


def downgrade() -> None:
    # Drops the usage log and the record of batches in flight (their results are
    # then never collected; the next daily run submits new ones).
    op.drop_table("ai_batch")
    op.drop_index("idx_ai_usage_created_at", table_name="ai_usage")
    op.drop_table("ai_usage")
    for table in ("product_review", "bakery_review"):
        with op.batch_alter_table(table) as batch:
            batch.drop_column("ai_checked_at")

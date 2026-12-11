"""Review moderation status and AI review summaries (A-2, A-3)

Revision ID: c4d2a9e6f1b3
Revises: b7c8e1d2a4f0
Create Date: 2026-12-11

- bakery_review / product_review: status ('approved' | 'pending' | 'rejected',
  server default 'approved', so every existing review stays public) and
  moderation_reason (nullable).
- New table review_summary: one stored AI summary per bakery or product.
  On PostgreSQL it gets row level security and the service_role_all policy,
  like every other table (see the baseline).

Additive and safe on live data: two columns with a server default or NULL, a
check constraint every existing row passes, and a new empty table.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c4d2a9e6f1b3"
down_revision: Union[str, None] = "b7c8e1d2a4f0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    for table in ("bakery_review", "product_review"):
        with op.batch_alter_table(table) as batch:
            batch.add_column(
                sa.Column("status", sa.String(length=16), nullable=False, server_default="approved")
            )
            batch.add_column(sa.Column("moderation_reason", sa.Text(), nullable=True))
            batch.create_check_constraint(
                f"check_{table}_status", "status IN ('approved', 'pending', 'rejected')"
            )

    op.create_table(
        "review_summary",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("bakery_id", sa.Integer(), nullable=True),
        sa.Column("product_id", sa.Integer(), nullable=True),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("review_count", sa.Integer(), nullable=False),
        sa.Column("source_hash", sa.String(length=64), nullable=False),
        sa.Column("model", sa.String(length=64), nullable=False),
        sa.Column("generated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "(bakery_id IS NULL) <> (product_id IS NULL)", name="check_review_summary_one_target"
        ),
        sa.ForeignKeyConstraint(["bakery_id"], ["bakery.id"], name="review_summary_bakery_id_fkey", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["product_id"], ["product.id"], name="review_summary_product_id_fkey", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="review_summary_pkey"),
        sa.UniqueConstraint("bakery_id", name="review_summary_bakery_id_key"),
        sa.UniqueConstraint("product_id", name="review_summary_product_id_key"),
    )

    if op.get_bind().dialect.name == "postgresql":
        op.execute('ALTER TABLE public."review_summary" ENABLE ROW LEVEL SECURITY')
        op.execute(
            """
            DO $$
            BEGIN
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role') THEN
                    CREATE POLICY service_role_all ON public."review_summary"
                        AS PERMISSIVE FOR ALL TO service_role USING (true) WITH CHECK (true);
                END IF;
            END
            $$;
            """
        )


def downgrade() -> None:
    # Drops the stored summaries (regenerated after an upgrade) and the
    # moderation state: held and rejected reviews would become public again.
    op.drop_table("review_summary")
    for table in ("product_review", "bakery_review"):
        with op.batch_alter_table(table) as batch:
            batch.drop_constraint(f"check_{table}_status", type_="check")
            batch.drop_column("moderation_reason")
            batch.drop_column("status")

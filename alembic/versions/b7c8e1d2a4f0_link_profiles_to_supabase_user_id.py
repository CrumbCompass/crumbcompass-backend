"""Link profiles to their Supabase Auth user by id (C-8)

Revision ID: b7c8e1d2a4f0
Revises: 66ecb76f2038
Create Date: 2026-12-10

Adds user.supabase_user_id (nullable, unique). Profiles used to be found by
email only, so an email change in Supabase Auth orphaned them. Existing rows
stay NULL and are linked on the user's next request or sign-in (by email,
once), so no backfill runs here.

Additive and safe on live data: one nullable column and a unique constraint
on a column that is all NULL. Row level security on "user" is unchanged.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b7c8e1d2a4f0"
down_revision: Union[str, None] = "66ecb76f2038"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("user") as batch:
        batch.add_column(sa.Column("supabase_user_id", sa.String(length=36), nullable=True))
        batch.create_unique_constraint("user_supabase_user_id_key", ["supabase_user_id"])


def downgrade() -> None:
    with op.batch_alter_table("user") as batch:
        batch.drop_constraint("user_supabase_user_id_key", type_="unique")
        batch.drop_column("supabase_user_id")

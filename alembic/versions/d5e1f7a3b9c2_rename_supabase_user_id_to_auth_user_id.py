"""Rename user.supabase_user_id to auth_user_id (provider-neutral)

Revision ID: d5e1f7a3b9c2
Revises: c4d2a9e6f1b3
Create Date: 2026-12-14

Part of reducing vendor lock-in: the column holds the login provider's user
id, which is Supabase Auth today but need not be. Values are unchanged; only
the column and its unique constraint are renamed.

Not additive, so code and schema must change together: the backend that ships
with this revision reads auth_user_id, and the previous backend reads
supabase_user_id. During a deploy the old instance can fail logged-in requests
for the minute or so until the new one takes over. Acceptable while there are
no real users (2026-12-14); otherwise deploy in a quiet moment.
"""
from typing import Sequence, Union

from alembic import op


revision: str = "d5e1f7a3b9c2"
down_revision: Union[str, None] = "c4d2a9e6f1b3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# Two batches: SQLite's batch mode recreates the table, and renaming a column
# and naming a constraint on it in the same pass loses the constraint.

def upgrade() -> None:
    with op.batch_alter_table("user") as batch:
        batch.drop_constraint("user_supabase_user_id_key", type_="unique")
        batch.alter_column("supabase_user_id", new_column_name="auth_user_id")
    with op.batch_alter_table("user") as batch:
        batch.create_unique_constraint("user_auth_user_id_key", ["auth_user_id"])


def downgrade() -> None:
    with op.batch_alter_table("user") as batch:
        batch.drop_constraint("user_auth_user_id_key", type_="unique")
        batch.alter_column("auth_user_id", new_column_name="supabase_user_id")
    with op.batch_alter_table("user") as batch:
        batch.create_unique_constraint("user_supabase_user_id_key", ["supabase_user_id"])

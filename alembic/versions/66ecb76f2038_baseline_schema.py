"""Baseline schema: the tables as they exist in Supabase on 2026-12-09

Revision ID: 66ecb76f2038
Revises:
Create Date: 2026-12-09

Why this revision id: the live Supabase database already has an
alembic_version table holding 66ecb76f2038, left by the Flask-Migrate
"Initial migration" of the original monorepo (dropped from this repo in
aa5b307). Reusing the id means the live database is already at this
revision, so `alembic upgrade head` there is a no-op and nobody has to stamp
it by hand.

The body is NOT the old file. It was rewritten to match what the live
database holds today (checked column by column, constraint by constraint and
index by index on 2026-12-09), which is also what app/models declares:

- The old migration's redundant unique indexes idx_category_name,
  idx_user_email and idx_user_username are gone from the live database (the
  UNIQUE constraints already index those columns), so they are not created.
- Every public table, alembic_version included, has row level security on
  with one policy, service_role_all (ALL, to service_role, USING true). The
  backend connects as the table owner and bypasses RLS; the point is that
  Supabase's anon/authenticated roles get nothing through the Data API.
  This part runs on PostgreSQL only, and the policy only where a
  service_role role exists (Supabase), so plain Postgres and SQLite work.

On an empty database (local Postgres, a new staging project) this creates the
full schema. On the live database it never runs.
"""
from typing import Sequence, Union

from alembic import context, op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "66ecb76f2038"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLES = ("bakery", "category", "user", "bakery_review", "subcategory", "product", "product_review")


def upgrade() -> None:
    op.create_table(
        "bakery",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("zip_code", sa.String(length=4), nullable=False),
        sa.Column("street_name", sa.String(length=80), nullable=False),
        sa.Column("street_number", sa.String(length=10), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.Column("image_url", sa.String(length=255), nullable=True),
        sa.Column("website_url", sa.String(length=255), nullable=True),
        sa.PrimaryKeyConstraint("id", name="bakery_pkey"),
    )
    op.create_index("idx_bakery_name", "bakery", ["name"])
    op.create_index("idx_bakery_street", "bakery", ["street_name", "street_number"])
    op.create_index("idx_bakery_zip", "bakery", ["zip_code"])

    op.create_table(
        "category",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id", name="category_pkey"),
        sa.UniqueConstraint("name", name="category_name_key"),
    )

    op.create_table(
        "user",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("username", sa.String(length=24), nullable=False),
        sa.Column("email", sa.String(length=50), nullable=False),
        sa.Column("password_hash", sa.String(length=128), nullable=False),
        sa.Column("profile_picture", sa.Integer(), nullable=True),
        sa.Column("is_admin", sa.Boolean(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id", name="user_pkey"),
        sa.UniqueConstraint("email", name="user_email_key"),
        sa.UniqueConstraint("username", name="user_username_key"),
    )

    op.create_table(
        "bakery_review",
        sa.Column("bakery_id", sa.Integer(), nullable=False),
        sa.Column("service_rating", sa.Integer(), nullable=True),
        sa.Column("price_rating", sa.Integer(), nullable=True),
        sa.Column("atmosphere_rating", sa.Integer(), nullable=True),
        sa.Column("location_rating", sa.Integer(), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("review", sa.Text(), nullable=True),
        sa.Column("overall_rating", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("atmosphere_rating IS NULL OR atmosphere_rating BETWEEN 1 AND 10", name="check_bakery_atmosphere_rating"),
        sa.CheckConstraint("location_rating IS NULL OR location_rating BETWEEN 1 AND 10", name="check_bakery_location_rating"),
        sa.CheckConstraint("overall_rating BETWEEN 1 AND 10", name="check_bakery_overall_rating"),
        sa.CheckConstraint("price_rating IS NULL OR price_rating BETWEEN 1 AND 10", name="check_bakery_price_rating"),
        sa.CheckConstraint("service_rating IS NULL OR service_rating BETWEEN 1 AND 10", name="check_bakery_service_rating"),
        sa.ForeignKeyConstraint(["bakery_id"], ["bakery.id"], name="bakery_review_bakery_id_fkey", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["user.id"], name="bakery_review_user_id_fkey", ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="bakery_review_pkey"),
    )
    op.create_index("idx_bakery_review_bakery_id", "bakery_review", ["bakery_id"])
    op.create_index("idx_bakery_review_user_id", "bakery_review", ["user_id"])

    op.create_table(
        "subcategory",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("category_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["category_id"], ["category.id"], name="subcategory_category_id_fkey", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="subcategory_pkey"),
    )
    op.create_index("idx_subcategory_category_id", "subcategory", ["category_id"])
    op.create_index("idx_subcategory_name", "subcategory", ["name"])
    op.create_index("idx_unique_category_subcategory", "subcategory", ["category_id", "name"], unique=True)

    op.create_table(
        "product",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("bakery_id", sa.Integer(), nullable=False),
        sa.Column("category_id", sa.Integer(), nullable=True),
        sa.Column("subcategory_id", sa.Integer(), nullable=True),
        sa.Column("image_url", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["bakery_id"], ["bakery.id"], name="product_bakery_id_fkey", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["category_id"], ["category.id"], name="product_category_id_fkey", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["subcategory_id"], ["subcategory.id"], name="product_subcategory_id_fkey", ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="product_pkey"),
    )
    op.create_index("idx_product_bakery_id", "product", ["bakery_id"])
    op.create_index("idx_product_category_id", "product", ["category_id"])
    op.create_index("idx_product_name", "product", ["name"])
    op.create_index("idx_product_subcategory_id", "product", ["subcategory_id"])

    op.create_table(
        "product_review",
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("taste_rating", sa.Integer(), nullable=True),
        sa.Column("price_rating", sa.Integer(), nullable=True),
        sa.Column("presentation_rating", sa.Integer(), nullable=True),
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("review", sa.Text(), nullable=True),
        sa.Column("overall_rating", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("overall_rating BETWEEN 1 AND 10", name="check_product_overall_rating"),
        sa.CheckConstraint("presentation_rating IS NULL OR presentation_rating BETWEEN 1 AND 10", name="check_product_presentation_rating"),
        sa.CheckConstraint("price_rating IS NULL OR price_rating BETWEEN 1 AND 10", name="check_product_price_rating"),
        sa.CheckConstraint("taste_rating IS NULL OR taste_rating BETWEEN 1 AND 10", name="check_product_taste_rating"),
        sa.ForeignKeyConstraint(["product_id"], ["product.id"], name="product_review_product_id_fkey", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["user.id"], name="product_review_user_id_fkey", ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="product_review_pkey"),
    )
    op.create_index("idx_product_review_product_id", "product_review", ["product_id"])
    op.create_index("idx_product_review_user_id", "product_review", ["user_id"])

    if op.get_bind().dialect.name == "postgresql":
        # alembic_version exists by now: Alembic creates it before the first revision runs.
        # It survives a downgrade, hence the NOT EXISTS check on the policy.
        for table in TABLES + ("alembic_version",):
            op.execute(f'ALTER TABLE public."{table}" ENABLE ROW LEVEL SECURITY')
            op.execute(
                f"""
                DO $$
                BEGIN
                    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role')
                       AND NOT EXISTS (SELECT 1 FROM pg_policies WHERE schemaname = 'public'
                                       AND tablename = '{table}' AND policyname = 'service_role_all') THEN
                        CREATE POLICY service_role_all ON public."{table}"
                            AS PERMISSIVE FOR ALL TO service_role USING (true) WITH CHECK (true);
                    END IF;
                END
                $$;
                """
            )


def downgrade() -> None:
    # Downgrading the baseline drops every table and all data in it. With the
    # default .env that is the live database, so it needs an explicit opt-in:
    #   alembic -x allow_drop_all=yes downgrade base
    if context.get_x_argument(as_dictionary=True).get("allow_drop_all") != "yes":
        raise RuntimeError(
            "Refusing to downgrade the baseline: it drops every table. "
            "If you really mean it (local database only), pass -x allow_drop_all=yes."
        )
    for table in ("product_review", "product", "subcategory", "bakery_review", "user", "category", "bakery"):
        op.drop_table(table)

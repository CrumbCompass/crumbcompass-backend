"""Revoke Supabase's anon/authenticated grants on the public schema

Revision ID: f3a9c7d1e5b2
Revises: e8f2b6c4a1d7
Create Date: 2026-12-21

Why (backend issue #45): Supabase gives the `anon` and `authenticated` roles
full privileges on every table, sequence and function that `postgres` or
`supabase_admin` creates in `public`. The backend never uses those roles (it
connects as the table owner and bypasses RLS), so the grants only widen what
a mistake could expose. Today row level security is the only thing between
the public anon key and the data, and the Supabase Advisors warn that every
table is visible in the GraphQL schema (lints 0026 and 0027).

What it does, on PostgreSQL only and only where the roles exist:
- REVOKE ALL on every table, sequence and function in `public` from anon and
  authenticated.
- ALTER DEFAULT PRIVILEGES so that objects created later by the migration
  role, `postgres` and `crumbcompass_api` are not granted to them either.
  A role the migration user may not change (staging: crumbcompass_api cannot
  alter postgres' defaults) is skipped with a notice; run the same statement
  as that role instead. `supabase_admin` defaults can't be changed by us, so
  every new table must keep RLS on with the service_role_all policy.

service_role keeps its grants. The backend and the web are unaffected: the
backend does not use these roles, and the web talks only to the backend.
Supabase Auth keeps working: it uses the `auth` schema, not `public`.

Idempotent. Downgrade does nothing on purpose: re-opening the grants would
undo a security fix.
"""
from typing import Sequence, Union

from alembic import op


revision: str = "f3a9c7d1e5b2"
down_revision: Union[str, None] = "e8f2b6c4a1d7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


UPGRADE_SQL = """
DO $$
DECLARE
    grantees text[] := ARRAY(
        SELECT rolname::text FROM pg_roles WHERE rolname IN ('anon', 'authenticated')
    );
    owner_role text;
BEGIN
    IF array_length(grantees, 1) IS NULL THEN
        RETURN;  -- plain PostgreSQL, not Supabase
    END IF;

    EXECUTE format('REVOKE ALL ON ALL TABLES IN SCHEMA public FROM %s',
                   array_to_string(ARRAY(SELECT quote_ident(g) FROM unnest(grantees) g), ', '));
    EXECUTE format('REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM %s',
                   array_to_string(ARRAY(SELECT quote_ident(g) FROM unnest(grantees) g), ', '));
    EXECUTE format('REVOKE ALL ON ALL FUNCTIONS IN SCHEMA public FROM %s',
                   array_to_string(ARRAY(SELECT quote_ident(g) FROM unnest(grantees) g), ', '));

    FOR owner_role IN
        SELECT rolname::text FROM pg_roles
        WHERE rolname IN ('postgres', 'crumbcompass_api') OR rolname = current_user
    LOOP
        BEGIN
            EXECUTE format(
                'ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA public REVOKE ALL ON TABLES FROM %s',
                owner_role, array_to_string(ARRAY(SELECT quote_ident(g) FROM unnest(grantees) g), ', '));
            EXECUTE format(
                'ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA public REVOKE ALL ON SEQUENCES FROM %s',
                owner_role, array_to_string(ARRAY(SELECT quote_ident(g) FROM unnest(grantees) g), ', '));
            EXECUTE format(
                'ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA public REVOKE ALL ON FUNCTIONS FROM %s',
                owner_role, array_to_string(ARRAY(SELECT quote_ident(g) FROM unnest(grantees) g), ', '));
        EXCEPTION WHEN insufficient_privilege THEN
            RAISE NOTICE 'Skipped default privileges for role %: not allowed as %', owner_role, current_user;
        END;
    END LOOP;
END
$$;
"""


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute(UPGRADE_SQL)


def downgrade() -> None:
    # Intentionally empty, see the module docstring.
    pass

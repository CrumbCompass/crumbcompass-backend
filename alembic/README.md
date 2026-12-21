# Database migrations (Alembic)

The schema is owned by Alembic. `app/models/` declares the tables; every change to them ships with a migration in `alembic/versions/`.

## Where it points

`alembic` uses `DATABASE_URL`, read the same way as the app (environment, then `.env`). **The default `.env` points at the live Supabase database.** Every command prints its target first (`[alembic] target database: ...`). For local work, always override it:

```bash
export DATABASE_URL=sqlite:///./local.db          # or a local Postgres
```

## Changing a model

```bash
export DATABASE_URL=postgresql://postgres@localhost:5432/crumbcompass_dev   # local, migrated to head
alembic upgrade head
# edit app/models/...
alembic revision --autogenerate -m "add bakery opening hours"
# READ the generated file: autogenerate misses renames (it drops and re-adds),
# server defaults and data backfills. Fix it by hand.
alembic upgrade head && alembic check                 # check = models and migrations agree
pytest tests/test_migrations.py
```

Rules for migrations that will run on live data:

- **Additive first.** New columns nullable or with a server default; backfill in the migration; tighten (`NOT NULL`, drop old column) in a later release once the code no longer needs the old shape.
- No `DROP` of a column or table that the deployed code still reads.
- Big tables: `CREATE INDEX CONCURRENTLY` (in an `op.get_context().autocommit_block()`).
- Every migration has a working `downgrade()` unless it destroys data; then say so in the docstring and the PR.

`tests/test_migrations.py` fails when the models and the migrations disagree, so a model change without a migration breaks CI.

## The live database

The live database already records revision `66ecb76f2038` (the baseline) in its `alembic_version` table, so it is at head today and `alembic upgrade head` there does nothing. New migrations reach it only through a deliberate `alembic upgrade head`, which a human runs or approves (hard rule in crumbcompass-docs `claude/WORKFLOW.md`: no Supabase change without a human). The deploy pipeline (I-2) will run it as a release step before the new backend starts.

To preview exactly what would run, without connecting:

```bash
alembic upgrade 66ecb76f2038:head --sql
```

## Baseline

`66ecb76f2038` creates the schema as it existed on 2026-12-09, including row level security with the `service_role_all` policy on every table (PostgreSQL only). Downgrading it drops every table, so it refuses unless you pass `-x allow_drop_all=yes`. Never do that against Supabase.

## SQLite

The test suite and `scripts/seed_local.py` still build SQLite databases straight from the models with `create_all`; that is for throwaway local data only. Migrations also run on SQLite (in batch mode), which the tests check.

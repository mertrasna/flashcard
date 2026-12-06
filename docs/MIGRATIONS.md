# Database migrations (Alembic)

## Why

Until Phase 2 the app called SQLAlchemy's `create_all()` on startup. That
creates tables that don't exist yet, but it **never changes a table that already
exists**. Phase 2 adds columns to `decks` and `cards`, and your Azure database
already has those tables, so `create_all()` would silently do nothing and the
app would crash on the missing columns.

A **migration** is a small, numbered script that changes the database from one
version to the next. **Alembic** is the standard migration tool for SQLAlchemy.

## How it works here

```
backend/app/migrations/versions/
  0001_baseline.py              the tables as they were (login, decks, cards)
  0002_levels_and_chapters.py   Phase 2
  0003_spaced_repetition.py     Phase 4: review_states and review_logs (only adds tables)
```

- Alembic adds one tiny table, `alembic_version`, holding the number of the
  last migration that ran (e.g. `0002`).
- Every time the app starts (`app/migrate.py`), it runs `alembic upgrade head`:
  every migration after the stored number, in order. If the database is up to
  date, nothing happens, so restarts and redeploys are safe.
- So deploying is unchanged: push, Jenkins builds and deploys, the new container
  starts, migrates the database, then serves requests.

`0001_baseline` is special: your Azure database was made by `create_all()` and
has no `alembic_version` yet, so 0001 only creates tables that are missing.
That makes it work on an empty laptop database and on Azure alike.

## What 0002 does to the Azure database

1. **Deletes all existing decks and cards** (we agreed to start clean). Users and
   login sessions are not touched.
2. Creates `levels` with A1 ... C2.
3. Adds `kind`, `level_id`, `chapter`, `owner_id` to `decks`.
4. Adds `gender`, `plural`, `praeteritum`, `partizip2`, `example` to `cards`.
5. Creates the 48 empty chapter decks (6 levels x 8 chapters).

Optional but a good habit before the first deploy with a migration: take a
backup. Azure Postgres Flexible Server keeps automatic backups (7 days by
default), so you can restore to a point in time from the portal if needed.

## Look at it yourself

Locally, with `docker compose up` running:

```bash
docker compose exec db psql -U flashcard flashcard
\dt                                  -- list tables: you'll see alembic_version and levels
SELECT * FROM alembic_version;       -- 0002
\d decks                             -- the new columns and constraints
SELECT code, count(*) FROM decks JOIN levels ON levels.id = decks.level_id GROUP BY code;
```

## Adding a migration later (Phase 3 and on)

1. Change the model in `backend/app/models.py`.
2. Let Alembic write a first draft by comparing the models with a database that
   is up to date (your local Docker one):

   ```bash
   cd backend
   source .venv/bin/activate
   export DATABASE_URL=postgresql+psycopg://flashcard:<your local password>@localhost:5432/flashcard
   alembic upgrade head                               # make sure the DB is current
   alembic revision --autogenerate -m "add personal decks" --rev-id 0003
   ```

3. **Read the generated file** in `app/migrations/versions/` and fix it.
   Autogenerate is a draft: it can't guess renames (it sees drop + add, which
   loses data) or data changes.
4. `alembic upgrade head` to apply it locally, then `alembic check`
   ("No new upgrade operations detected" means models and migrations agree).
5. Run the tests. They run every migration from scratch on SQLite each time.

Rules of thumb:

- Never edit a migration that already ran on Azure. Write a new one.
- Keep them small, one change per migration.
- Migrations run when the container starts. Fine with one replica, which is
  what we have. With many replicas you'd run them as a separate pipeline step
  before deploying.

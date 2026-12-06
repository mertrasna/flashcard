"""Alembic's entry point: connects to the database and runs the migrations.

The connection comes from app/db.py (DATABASE_URL), so the app, the tests and
the `alembic` command all talk to the same database the same way.
"""
from alembic import context

from app import models  # noqa: F401  (registers the tables on Base.metadata)
from app.db import Base, engine

config = context.config


def run() -> None:
    # app/migrate.py hands us an open connection; the alembic CLI does not.
    connection = config.attributes.get("connection")
    if connection is None:
        with engine.begin() as connection:
            _run(connection)
    else:
        _run(connection)


def _run(connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,  # lets `alembic revision --autogenerate` compare
        # SQLite (used by the tests) can't ALTER most things, so Alembic copies
        # the table instead. On Postgres this changes nothing.
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


run()

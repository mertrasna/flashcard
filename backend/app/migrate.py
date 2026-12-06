"""Bring the database schema up to date on startup ("alembic upgrade head").

Alembic keeps a one-row table, alembic_version, holding the id of the last
migration that ran. On startup we run every migration in
app/migrations/versions/ that comes after it, in order. A database that is
already up to date is left alone, so restarting the app is always safe.
"""
import logging
import time
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy.exc import OperationalError

from .db import engine

log = logging.getLogger("flashcard")
MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


def upgrade_to_latest(retries: int = 10, delay: float = 3.0) -> None:
    # The database may still be starting (docker-compose) or waking up (Azure),
    # so retry the connection for a while first.
    for attempt in range(1, retries + 1):
        try:
            with engine.begin() as connection:
                cfg = Config()
                cfg.set_main_option("script_location", str(MIGRATIONS_DIR))
                cfg.attributes["connection"] = connection
                command.upgrade(cfg, "head")
            return
        except OperationalError:
            if attempt == retries:
                raise
            log.warning("Database not ready (attempt %s/%s), retrying...", attempt, retries)
            time.sleep(delay)

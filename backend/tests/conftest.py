import os

# Tests use an in-memory SQLite database, so they need no Postgres.
# These must be set before the app is imported.
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["COOKIE_SECURE"] = "false"  # the test client talks plain http://
os.environ["ADMIN_EMAIL"] = "admin@example.com"
os.environ["GOOGLE_CLIENT_ID"] = "test-client-id"
os.environ["GOOGLE_CLIENT_SECRET"] = "test-client-secret"  # fake; Google is never called

import pytest
from fastapi.testclient import TestClient

from sqlalchemy import MetaData

from app.db import SessionLocal, engine
from app.main import app
from app.models import User
from app.security import attempts_per_ip, failed_logins_per_email


@pytest.fixture()
def anon():
    """A browser that is not logged in."""
    # Empty the database completely (including Alembic's version table), so
    # every test starts from nothing and the migrations run from scratch.
    everything = MetaData()
    everything.reflect(engine)
    everything.drop_all(engine)
    attempts_per_ip.clear()
    failed_logins_per_email.clear()
    with TestClient(app) as c:  # "with" runs the startup code (migrations)
        yield c


@pytest.fixture()
def client(anon):
    """A browser logged in as a normal user."""
    r = anon.post("/api/auth/signup", json={"email": "learner@example.com", "password": "correct horse"})
    assert r.status_code == 201
    return anon


@pytest.fixture()
def admin(anon):
    """A browser logged in as an admin."""
    r = anon.post("/api/auth/signup", json={"email": "teacher@example.com", "password": "correct horse"})
    assert r.status_code == 201
    with SessionLocal() as db:
        db.get(User, r.json()["id"]).role = "admin"
        db.commit()
    return anon

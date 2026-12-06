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

from app.db import Base, engine
from app.main import app
from app.security import attempts_per_ip, failed_logins_per_email


@pytest.fixture()
def anon():
    """A browser that is not logged in."""
    Base.metadata.drop_all(engine)
    attempts_per_ip.clear()
    failed_logins_per_email.clear()
    with TestClient(app) as c:  # "with" runs the startup code that creates tables
        yield c


@pytest.fixture()
def client(anon):
    """A browser logged in as a normal user."""
    r = anon.post("/api/auth/signup", json={"email": "learner@example.com", "password": "correct horse"})
    assert r.status_code == 201
    return anon

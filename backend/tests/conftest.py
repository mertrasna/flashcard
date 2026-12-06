import os

# Tests use an in-memory SQLite database, so they need no Postgres.
# This must be set before the app is imported.
os.environ["DATABASE_URL"] = "sqlite://"

import pytest
from fastapi.testclient import TestClient

from app.db import Base, engine
from app.main import app


@pytest.fixture()
def client():
    Base.metadata.drop_all(engine)
    with TestClient(app) as c:  # "with" runs the startup code that creates tables
        yield c

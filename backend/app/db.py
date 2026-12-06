"""Database setup.

The app reads its connection string from the DATABASE_URL environment variable:
- locally, docker-compose sets it to the Postgres container
- on Azure, Container Apps injects it from a secret that Terraform created
- in tests, it points at an in-memory SQLite database
"""
import os

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import StaticPool

DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite://")

if DATABASE_URL.startswith("sqlite"):
    # One shared in-memory connection, so every request sees the same data.
    engine = create_engine(
        DATABASE_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
else:
    # pool_pre_ping reconnects cleanly after Azure Postgres drops idle connections.
    engine = create_engine(DATABASE_URL, pool_pre_ping=True)

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_session():
    """FastAPI dependency: one database session per request."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()

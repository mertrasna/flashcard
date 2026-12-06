"""Baseline: the tables as they were before Alembic (scaffold + Phase 1 login).

Until now the app created tables with SQLAlchemy's create_all() on startup.
Your Azure database therefore already has some or all of these tables, but no
record of which migrations ran. So this first migration only creates the
tables that are missing, which makes it safe on:
  - a brand-new, empty database (creates everything)
  - the Azure database before Phase 1 (has decks/cards, gets users/sessions)
  - the Azure database after Phase 1 (has everything, does nothing)

Revision ID: 0001
Revises:
"""
import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    existing = set(sa.inspect(op.get_bind()).get_table_names())

    if "users" not in existing:
        op.create_table(
            "users",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("email", sa.String(320), nullable=False),
            sa.Column("email_verified", sa.Boolean, nullable=False),
            sa.Column("password_hash", sa.String(255)),
            sa.Column("google_sub", sa.String(255), unique=True),
            sa.Column("role", sa.String(20), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_users_email", "users", ["email"], unique=True)

    if "sessions" not in existing:
        op.create_table(
            "sessions",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("token_hash", sa.String(64), nullable=False),
            sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_sessions_token_hash", "sessions", ["token_hash"], unique=True)
        op.create_index("ix_sessions_user_id", "sessions", ["user_id"])

    if "decks" not in existing:
        op.create_table(
            "decks",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("name", sa.String(200), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )

    if "cards" not in existing:
        op.create_table(
            "cards",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("deck_id", sa.Integer, sa.ForeignKey("decks.id", ondelete="CASCADE"), nullable=False),
            sa.Column("front", sa.Text, nullable=False),
            sa.Column("back", sa.Text, nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_cards_deck_id", "cards", ["deck_id"])


def downgrade() -> None:
    # Deliberately empty: we never want a downgrade to drop the login tables.
    pass

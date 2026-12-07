"""General decks: a third kind of deck, next to chapters and personal decks.

  chapter   the class textbook, Kapitel 1-8 per level (admins fill them)
  personal  one user's own deck
  general   built-in decks per level for everyone ("Top 100", "Familie", ...),
            loaded from CSV files in app/content/general/ (see app/general_decks.py)

This only widens the kind check and adds two columns:

  slug      stable id of a general deck within its level, e.g. "top-100",
            so the loader finds the same deck again on every start
  position  sort order of general decks on the level page

Nothing existing is changed or deleted, so this is safe on the live database.

Revision ID: 0004
Revises: 0003
"""
import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # "batch" mode is for SQLite in the tests; on Postgres these are plain ALTER TABLEs.
    with op.batch_alter_table("decks") as t:
        t.add_column(sa.Column("slug", sa.String(100), nullable=True))
        t.add_column(sa.Column("position", sa.Integer, nullable=True))
        t.create_unique_constraint("uq_decks_level_slug", ["level_id", "slug"])
        t.drop_constraint("ck_decks_kind", type_="check")
        t.create_check_constraint("ck_decks_kind", "kind IN ('chapter', 'personal', 'general')")


def downgrade() -> None:
    op.execute("DELETE FROM review_logs WHERE card_id IN "
               "(SELECT cards.id FROM cards JOIN decks ON decks.id = cards.deck_id WHERE decks.kind = 'general')")
    op.execute("DELETE FROM review_states WHERE card_id IN "
               "(SELECT cards.id FROM cards JOIN decks ON decks.id = cards.deck_id WHERE decks.kind = 'general')")
    op.execute("DELETE FROM cards WHERE deck_id IN (SELECT id FROM decks WHERE kind = 'general')")
    op.execute("DELETE FROM decks WHERE kind = 'general'")
    with op.batch_alter_table("decks") as t:
        t.drop_constraint("ck_decks_kind", type_="check")
        t.create_check_constraint("ck_decks_kind", "kind IN ('chapter', 'personal')")
        t.drop_constraint("uq_decks_level_slug", type_="unique")
        t.drop_column("position")
        t.drop_column("slug")

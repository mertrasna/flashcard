"""Phase 2: levels (A1-C2), 8 chapter decks per level, grammar fields on cards.

What it does, in order:
  1. Deletes all existing decks and cards (agreed: start clean).
  2. Creates the levels table and fills in A1 ... C2.
  3. Adds kind / level_id / chapter / owner_id to decks.
  4. Adds gender / plural / praeteritum / partizip2 / example to cards.
  5. Creates the 48 chapter decks (6 levels x 8 chapters), empty.

Revision ID: 0002
Revises: 0001
"""
from datetime import datetime, timezone

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

LEVELS = ["A1", "A2", "B1", "B2", "C1", "C2"]
CHAPTERS = 8


def upgrade() -> None:
    # 1. Start clean. Cards first, because they point at decks.
    op.execute("DELETE FROM cards")
    op.execute("DELETE FROM decks")

    # 2. Levels.
    levels = op.create_table(
        "levels",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("code", sa.String(2), nullable=False, unique=True),
        sa.Column("position", sa.Integer, nullable=False),
    )
    op.bulk_insert(levels, [{"code": c, "position": i} for i, c in enumerate(LEVELS, start=1)])

    # 3. Decks. "batch" mode is for SQLite in the tests; on Postgres these are plain ALTER TABLEs.
    with op.batch_alter_table("decks") as t:
        t.add_column(sa.Column("kind", sa.String(20), nullable=False, server_default="chapter"))
        t.add_column(sa.Column("level_id", sa.Integer, nullable=True))
        t.add_column(sa.Column("chapter", sa.Integer, nullable=True))
        t.add_column(sa.Column("owner_id", sa.Integer, nullable=True))
        t.create_foreign_key("fk_decks_level_id", "levels", ["level_id"], ["id"])
        t.create_foreign_key("fk_decks_owner_id", "users", ["owner_id"], ["id"], ondelete="CASCADE")
        t.create_index("ix_decks_level_id", ["level_id"])
        t.create_index("ix_decks_owner_id", ["owner_id"])
        t.create_unique_constraint("uq_decks_level_chapter", ["level_id", "chapter"])
        t.create_check_constraint("ck_decks_kind", "kind IN ('chapter', 'personal')")
        t.create_check_constraint("ck_decks_chapter_range", "chapter BETWEEN 1 AND 8")

    # 4. Cards: optional grammar fields.
    with op.batch_alter_table("cards") as t:
        t.add_column(sa.Column("gender", sa.String(3), nullable=True))
        t.add_column(sa.Column("plural", sa.Text, nullable=True))
        t.add_column(sa.Column("praeteritum", sa.Text, nullable=True))
        t.add_column(sa.Column("partizip2", sa.Text, nullable=True))
        t.add_column(sa.Column("example", sa.Text, nullable=True))

    # 5. One empty deck per level + chapter. Inserted without ids, so Postgres'
    # id counter stays correct for decks created later.
    conn = op.get_bind()
    level_ids = dict(conn.execute(sa.text("SELECT code, id FROM levels")).all())
    decks = sa.table(
        "decks",
        sa.column("name", sa.String), sa.column("kind", sa.String),
        sa.column("level_id", sa.Integer), sa.column("chapter", sa.Integer),
        sa.column("created_at", sa.DateTime(timezone=True)),
    )
    now = datetime.now(timezone.utc)
    op.bulk_insert(decks, [
        {"name": f"Kapitel {n}", "kind": "chapter", "level_id": level_ids[code], "chapter": n, "created_at": now}
        for code in LEVELS for n in range(1, CHAPTERS + 1)
    ])


def downgrade() -> None:
    with op.batch_alter_table("cards") as t:
        for col in ("example", "partizip2", "praeteritum", "plural", "gender"):
            t.drop_column(col)
    op.execute("DELETE FROM cards")
    op.execute("DELETE FROM decks")
    with op.batch_alter_table("decks") as t:
        t.drop_constraint("ck_decks_chapter_range", type_="check")
        t.drop_constraint("ck_decks_kind", type_="check")
        t.drop_constraint("uq_decks_level_chapter", type_="unique")
        t.drop_index("ix_decks_owner_id")
        t.drop_index("ix_decks_level_id")
        t.drop_constraint("fk_decks_owner_id", type_="foreignkey")
        t.drop_constraint("fk_decks_level_id", type_="foreignkey")
        for col in ("owner_id", "chapter", "level_id", "kind"):
            t.drop_column(col)
    op.drop_table("levels")

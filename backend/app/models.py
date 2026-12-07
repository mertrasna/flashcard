"""Database tables.

users / sessions   who is logged in (Phase 1)
levels             A1, A2, B1, B2, C1, C2 (fixed, created by a migration)
decks              a set of cards. Three kinds:
                     chapter:  shared by the class, one per level + chapter (1-8),
                               only admins can change its cards
                     personal: owned by one user, private to them (Phase 3)
                     general:  built-in decks per level for everyone ("Top 100",
                               "Familie", ...), loaded from app/content/general/;
                               read-only in the app, change the CSV files instead
cards              one word: front = German, back = English, plus optional
                   grammar fields
review_states      spaced repetition (Phase 4): where one user is with one
                   card, e.g. "next due in 6 days". Chapter cards are shared,
                   but everyone has their own review state for them.
review_logs        every answer (Again/Hard/Good/Easy) ever given, so the
                   scheduler's settings can be tuned to real data later

The tables are created and changed by Alembic migrations in app/migrations/,
not by this file. If you change a model, add a migration too (see docs/MIGRATIONS.md).
"""
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean, CheckConstraint, DateTime, Float, ForeignKey, Index, Integer, SmallInteger, String, Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Always stored lower-case, so "Mert@x.com" and "mert@x.com" are one account.
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    # True once Google has confirmed the address. Email sign-ups start False.
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    # argon2 hash; None for accounts that only use Google.
    password_hash: Mapped[str | None] = mapped_column(String(255), default=None)
    # Google's permanent ID for the person ("sub"), set on first Google sign-in.
    google_sub: Mapped[str | None] = mapped_column(String(255), unique=True, default=None)
    role: Mapped[str] = mapped_column(String(20), default="user")  # "user" or "admin"
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class LoginSession(Base):
    """One row per logged-in browser.

    The browser holds a random token in a cookie; we store only its SHA-256
    hash, so a leaked database backup can't be used to log in. Logging out
    deletes the row, which ends that session immediately.
    """

    __tablename__ = "sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship()


class Level(Base):
    __tablename__ = "levels"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(2), unique=True)  # "A1" ... "C2"
    position: Mapped[int] = mapped_column(Integer)  # sort order: A1=1 ... C2=6


CHAPTERS_PER_LEVEL = 8
DECK_KINDS = ("chapter", "personal", "general")


class Deck(Base):
    __tablename__ = "decks"
    __table_args__ = (
        # At most one deck per level + chapter. (Personal decks have NULLs here,
        # and NULLs never clash in a unique constraint.)
        UniqueConstraint("level_id", "chapter", name="uq_decks_level_chapter"),
        # At most one general deck per level + slug.
        UniqueConstraint("level_id", "slug", name="uq_decks_level_slug"),
        CheckConstraint("kind IN ('chapter', 'personal', 'general')", name="ck_decks_kind"),
        CheckConstraint("chapter BETWEEN 1 AND 8", name="ck_decks_chapter_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(20), default="chapter")
    level_id: Mapped[int | None] = mapped_column(ForeignKey("levels.id"), default=None, index=True)
    chapter: Mapped[int | None] = mapped_column(Integer, default=None)
    # General decks only: stable id within the level ("top-100") and sort order.
    slug: Mapped[str | None] = mapped_column(String(100), default=None)
    position: Mapped[int | None] = mapped_column(Integer, default=None)
    # Who owns a personal deck. Empty for chapter decks, which belong to the class.
    owner_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), default=None, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    level: Mapped[Level | None] = relationship()
    cards: Mapped[list["Card"]] = relationship(
        back_populates="deck", cascade="all, delete-orphan", order_by="Card.id"
    )


class Card(Base):
    __tablename__ = "cards"

    id: Mapped[int] = mapped_column(primary_key=True)
    deck_id: Mapped[int] = mapped_column(ForeignKey("decks.id", ondelete="CASCADE"), index=True)
    front: Mapped[str] = mapped_column(Text)  # German
    back: Mapped[str] = mapped_column(Text)   # English
    # Optional grammar. Empty when it doesn't apply (e.g. no gender for verbs).
    gender: Mapped[str | None] = mapped_column(String(3), default=None)  # der / die / das
    plural: Mapped[str | None] = mapped_column(Text, default=None)        # nouns: Häuser
    praeteritum: Mapped[str | None] = mapped_column(Text, default=None)   # verbs: lief
    partizip2: Mapped[str | None] = mapped_column(Text, default=None)     # verbs: ist gelaufen
    example: Mapped[str | None] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    deck: Mapped[Deck] = relationship(back_populates="cards")


class ReviewState(Base):
    """One user's spaced-repetition progress on one card.

    There's no row until the user first answers the card; until then it's
    "new" for them. The columns mirror the fsrs package's Card object
    (see app/srs.py), so the scheduler can pick up where it left off.
    """

    __tablename__ = "review_states"
    __table_args__ = (
        UniqueConstraint("user_id", "card_id", name="uq_review_states_user_card"),
        # "Which of my cards are due?" is the most common question.
        Index("ix_review_states_user_due", "user_id", "due"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    card_id: Mapped[int] = mapped_column(ForeignKey("cards.id", ondelete="CASCADE"), index=True)
    # 1 = learning, 2 = review (learned), 3 = relearning (forgot it, practising again)
    state: Mapped[int] = mapped_column(SmallInteger)
    step: Mapped[int | None] = mapped_column(SmallInteger, default=None)   # which learning step
    stability: Mapped[float | None] = mapped_column(Float, default=None)   # days until recall drops to 90%
    difficulty: Mapped[float | None] = mapped_column(Float, default=None)  # 1 (easy) ... 10 (hard)
    due: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_review: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    reps: Mapped[int] = mapped_column(Integer, default=0)     # how many times answered
    lapses: Mapped[int] = mapped_column(Integer, default=0)   # how many times forgotten after learning
    # When the user first saw the card. Used for the "new cards per day" limit.
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ReviewLog(Base):
    """One answer. Never changed, only added to."""

    __tablename__ = "review_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    card_id: Mapped[int] = mapped_column(ForeignKey("cards.id", ondelete="CASCADE"), index=True)
    rating: Mapped[int] = mapped_column(SmallInteger)  # 1 Again, 2 Hard, 3 Good, 4 Easy
    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    duration_ms: Mapped[int | None] = mapped_column(Integer, default=None)  # time spent on the card

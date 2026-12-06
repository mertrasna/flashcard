"""Database tables.

users / sessions   who is logged in (Phase 1)
levels             A1, A2, B1, B2, C1, C2 (fixed, created by a migration)
decks              a set of cards. Two kinds:
                     chapter:  shared by the class, one per level + chapter (1-8),
                               only admins can change its cards
                     personal: owned by one user (Phase 3, not used yet)
cards              one word: front = German, back = English, plus optional
                   grammar fields

The tables are created and changed by Alembic migrations in app/migrations/,
not by this file. If you change a model, add a migration too (see docs/MIGRATIONS.md).
"""
from datetime import datetime, timezone

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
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
DECK_KINDS = ("chapter", "personal")


class Deck(Base):
    __tablename__ = "decks"
    __table_args__ = (
        # At most one deck per level + chapter. (Personal decks have NULLs here,
        # and NULLs never clash in a unique constraint.)
        UniqueConstraint("level_id", "chapter", name="uq_decks_level_chapter"),
        CheckConstraint("kind IN ('chapter', 'personal')", name="ck_decks_kind"),
        CheckConstraint("chapter BETWEEN 1 AND 8", name="ck_decks_chapter_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(20), default="chapter")
    level_id: Mapped[int | None] = mapped_column(ForeignKey("levels.id"), default=None, index=True)
    chapter: Mapped[int | None] = mapped_column(Integer, default=None)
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

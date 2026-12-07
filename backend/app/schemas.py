"""Request and response shapes for the API (validated by Pydantic)."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class DeckIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class DeckOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    kind: str
    level: str | None = None   # "A1" ... "C2" for chapter and general decks
    chapter: int | None = None
    card_count: int = 0
    can_edit: bool = False     # lets the page show or hide the edit controls
    # Spaced repetition, for the logged-in user (Phase 4):
    due: int = 0               # cards to review today
    new: int = 0               # new cards they can still start today
    learned: int = 0           # cards past the learning steps


class ChapterOut(BaseModel):
    deck_id: int
    chapter: int
    name: str
    card_count: int
    due: int = 0
    new: int = 0
    learned: int = 0


class GeneralDeckOut(BaseModel):
    """A built-in deck for everyone, e.g. "Top 100" (see app/general_decks.py)."""
    deck_id: int
    slug: str                  # in the address: /#/A1/top-100
    name: str
    card_count: int
    due: int = 0
    new: int = 0
    learned: int = 0


class LevelOut(BaseModel):
    code: str
    chapters: list[ChapterOut]          # the class textbook, Kapitel 1-8
    decks: list[GeneralDeckOut] = []    # built-in general decks


def _blank_to_none(v):
    if isinstance(v, str):
        v = v.strip()
        return v or None
    return v


class CardIn(BaseModel):
    front: str = Field(min_length=1, max_length=500)   # German
    back: str = Field(min_length=1, max_length=500)    # English
    gender: Literal["der", "die", "das"] | None = None
    plural: str | None = Field(default=None, max_length=200)
    praeteritum: str | None = Field(default=None, max_length=200)
    partizip2: str | None = Field(default=None, max_length=200)
    example: str | None = Field(default=None, max_length=1000)

    @field_validator("front", "back", mode="before")
    @classmethod
    def _strip(cls, v):
        return v.strip() if isinstance(v, str) else v

    @field_validator("gender", mode="before")
    @classmethod
    def _gender(cls, v):
        v = _blank_to_none(v)
        return v.lower() if isinstance(v, str) else v

    @field_validator("plural", "praeteritum", "partizip2", "example", mode="before")
    @classmethod
    def _optional(cls, v):
        return _blank_to_none(v)


class CardOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    deck_id: int
    front: str
    back: str
    gender: str | None
    plural: str | None
    praeteritum: str | None
    partizip2: str | None
    example: str | None


class ImportIn(BaseModel):
    csv: str = Field(max_length=1_000_000)   # the file's text; about 1 MB is plenty
    replace: bool = False                    # True: delete the chapter's cards first


class ImportOut(BaseModel):
    imported: int
    replaced: int


# ---------- Spaced repetition ----------

class StudyItem(BaseModel):
    card: CardOut
    kind: Literal["new", "learning", "review"]
    due: datetime | None          # None for new cards
    previews: dict[int, str]      # rating -> next interval, e.g. {1: "1m", 3: "10m", 4: "8d"}


class StudyOut(BaseModel):
    items: list[StudyItem]        # learning and review cards first, then new ones


class ReviewIn(BaseModel):
    rating: int = Field(ge=1, le=4)                                # 1 Again, 2 Hard, 3 Good, 4 Easy
    duration_ms: int | None = Field(default=None, ge=0, le=3_600_000)


class ReviewOut(BaseModel):
    due: datetime
    interval: str                 # "10m", "3d", ...
    # The card again, if it comes back later in today's session (learning steps).
    again: StudyItem | None = None


# ---------- Auth ----------

class SignupIn(BaseModel):
    email: EmailStr
    # 8 is the minimum NIST recommends; the max stops huge inputs from making
    # hashing slow on purpose.
    password: str = Field(min_length=8, max_length=128)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    role: str

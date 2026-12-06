"""Request and response shapes for the API (validated by Pydantic)."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class DeckIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class DeckOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    kind: str
    level: str | None = None   # "A1" ... "C2" for chapter decks
    chapter: int | None = None
    card_count: int = 0
    can_edit: bool = False     # lets the page show or hide the edit controls


class ChapterOut(BaseModel):
    deck_id: int
    chapter: int
    name: str
    card_count: int


class LevelOut(BaseModel):
    code: str
    chapters: list[ChapterOut]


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

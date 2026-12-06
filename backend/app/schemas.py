"""Request and response shapes for the API (validated by Pydantic)."""
from pydantic import BaseModel, ConfigDict, Field


class DeckIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class DeckOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    card_count: int = 0


class CardIn(BaseModel):
    front: str = Field(min_length=1)
    back: str = Field(min_length=1)


class CardOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    deck_id: int
    front: str
    back: str

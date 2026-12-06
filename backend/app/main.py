"""Flashcard API.

All API routes live under /api. Everything else is the React frontend, which
the Docker image copies into ./static, so one container serves both.
"""
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, Depends, FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from . import auth
from .csv_import import CsvError, parse_cards
from .db import get_session
from .migrate import upgrade_to_latest
from .models import Card, Deck, Level, User
from .schemas import (
    CardIn, CardOut, ChapterOut, DeckIn, DeckOut, ImportIn, ImportOut, LevelOut,
)
from .security import current_user


@asynccontextmanager
async def lifespan(app: FastAPI):
    upgrade_to_latest()  # run any new database migrations first
    yield


app = FastAPI(title="Flashcard API", lifespan=lifespan)
app.include_router(auth.router)

# Every route on this router needs a logged-in user; FastAPI runs
# current_user first and answers 401 if there's no valid session cookie.
api = APIRouter(prefix="/api", dependencies=[Depends(current_user)])


@app.get("/api/health")
def health(session: Session = Depends(get_session)):
    """Used by docker-compose, Jenkins and you to check the app and database are up."""
    session.execute(text("SELECT 1"))
    return {"status": "ok"}


# ---------- Who may do what ----------
#
#   chapter decks:  every logged-in user can read; only admins can change
#   personal decks: only the owner (and admins) can read or change (Phase 3)

def can_read(user: User, deck: Deck) -> bool:
    return deck.kind == "chapter" or user.role == "admin" or deck.owner_id == user.id


def can_edit(user: User, deck: Deck) -> bool:
    if user.role == "admin":
        return True
    return deck.kind == "personal" and deck.owner_id == user.id


def _get_deck(session: Session, deck_id: int, user: User, edit: bool = False) -> Deck:
    deck = session.get(Deck, deck_id)
    # Someone else's personal deck answers 404, not 403, so its id doesn't leak.
    if deck is None or not can_read(user, deck):
        raise HTTPException(status_code=404, detail="Deck not found")
    if edit and not can_edit(user, deck):
        raise HTTPException(status_code=403, detail="Only admins can change chapter words")
    return deck


def _deck_out(session: Session, deck: Deck, user: User) -> DeckOut:
    count = session.scalar(select(func.count(Card.id)).where(Card.deck_id == deck.id))
    return DeckOut(
        id=deck.id, name=deck.name, kind=deck.kind,
        level=deck.level.code if deck.level else None, chapter=deck.chapter,
        card_count=count, can_edit=can_edit(user, deck),
    )


# ---------- Levels and chapters ----------

@api.get("/levels", response_model=list[LevelOut])
def list_levels(session: Session = Depends(get_session)):
    """All levels with their 8 chapters and how many words each has."""
    rows = session.execute(
        select(Level.code, Deck.id, Deck.chapter, Deck.name, func.count(Card.id))
        .join(Deck, Deck.level_id == Level.id)
        .outerjoin(Card, Card.deck_id == Deck.id)
        .where(Deck.kind == "chapter")
        .group_by(Level.code, Level.position, Deck.id, Deck.chapter, Deck.name)
        .order_by(Level.position, Deck.chapter)
    ).all()
    levels: dict[str, LevelOut] = {}
    for code, deck_id, chapter, name, count in rows:
        level = levels.setdefault(code, LevelOut(code=code, chapters=[]))
        level.chapters.append(ChapterOut(deck_id=deck_id, chapter=chapter, name=name, card_count=count))
    return list(levels.values())


# ---------- Decks ----------

@api.get("/decks/{deck_id}", response_model=DeckOut)
def get_deck(deck_id: int, session: Session = Depends(get_session), user: User = Depends(current_user)):
    return _deck_out(session, _get_deck(session, deck_id, user), user)


@api.put("/decks/{deck_id}", response_model=DeckOut)
def rename_deck(deck_id: int, body: DeckIn, session: Session = Depends(get_session),
                user: User = Depends(current_user)):
    """Give a chapter its textbook title, e.g. "Kapitel 3: Essen und Trinken"."""
    deck = _get_deck(session, deck_id, user, edit=True)
    deck.name = body.name.strip()
    session.commit()
    return _deck_out(session, deck, user)


# ---------- Cards ----------

@api.get("/decks/{deck_id}/cards", response_model=list[CardOut])
def list_cards(deck_id: int, session: Session = Depends(get_session), user: User = Depends(current_user)):
    return _get_deck(session, deck_id, user).cards


@api.post("/decks/{deck_id}/cards", response_model=CardOut, status_code=201)
def create_card(deck_id: int, body: CardIn, session: Session = Depends(get_session),
                user: User = Depends(current_user)):
    _get_deck(session, deck_id, user, edit=True)
    card = Card(deck_id=deck_id, **body.model_dump())
    session.add(card)
    session.commit()
    return card


@api.post("/decks/{deck_id}/import", response_model=ImportOut)
def import_cards(deck_id: int, body: ImportIn, session: Session = Depends(get_session),
                 user: User = Depends(current_user)):
    """Bulk-add words from CSV text. All rows import, or none do."""
    _get_deck(session, deck_id, user, edit=True)
    try:
        cards = parse_cards(body.csv)
    except CsvError as e:
        raise HTTPException(status_code=422, detail=e.errors)
    replaced = 0
    if body.replace:
        replaced = session.execute(delete(Card).where(Card.deck_id == deck_id)).rowcount
    session.add_all(Card(deck_id=deck_id, **c.model_dump()) for c in cards)
    session.commit()
    return ImportOut(imported=len(cards), replaced=replaced)


def _get_card(session: Session, card_id: int, user: User) -> Card:
    card = session.get(Card, card_id)
    if card is None or not can_read(user, card.deck):
        raise HTTPException(status_code=404, detail="Card not found")
    if not can_edit(user, card.deck):
        raise HTTPException(status_code=403, detail="Only admins can change chapter words")
    return card


@api.put("/cards/{card_id}", response_model=CardOut)
def update_card(card_id: int, body: CardIn, session: Session = Depends(get_session),
                user: User = Depends(current_user)):
    card = _get_card(session, card_id, user)
    for field, value in body.model_dump().items():
        setattr(card, field, value)
    session.commit()
    return card


@api.delete("/cards/{card_id}", status_code=204)
def delete_card(card_id: int, session: Session = Depends(get_session), user: User = Depends(current_user)):
    session.delete(_get_card(session, card_id, user))
    session.commit()


app.include_router(api)


# ---------- Frontend ----------

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
if STATIC_DIR.is_dir():
    # html=True serves index.html for "/", so the React app loads at the root URL.
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="frontend")

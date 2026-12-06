"""Flashcard API.

All API routes live under /api. Everything else is the React frontend, which
the Docker image copies into ./static, so one container serves both.
"""
import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, Depends, FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from . import auth
from .db import Base, engine, get_session
from .models import Card, Deck
from .schemas import CardIn, CardOut, DeckIn, DeckOut
from .security import current_user

log = logging.getLogger("flashcard")


def create_tables(retries: int = 10, delay: float = 3.0) -> None:
    """Create tables if they don't exist yet.

    This is our simple "migration". The database may still be starting
    (docker-compose) or waking up (Azure), so retry for a while first.
    """
    for attempt in range(1, retries + 1):
        try:
            Base.metadata.create_all(engine)
            return
        except OperationalError:
            if attempt == retries:
                raise
            log.warning("Database not ready (attempt %s/%s), retrying...", attempt, retries)
            time.sleep(delay)


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_tables()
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


# ---------- Decks ----------

@api.get("/decks", response_model=list[DeckOut])
def list_decks(session: Session = Depends(get_session)):
    rows = session.execute(
        select(Deck, func.count(Card.id))
        .outerjoin(Card)
        .group_by(Deck.id)
        .order_by(Deck.id)
    ).all()
    return [DeckOut(id=d.id, name=d.name, card_count=n) for d, n in rows]


@api.post("/decks", response_model=DeckOut, status_code=201)
def create_deck(body: DeckIn, session: Session = Depends(get_session)):
    deck = Deck(name=body.name.strip())
    session.add(deck)
    session.commit()
    return DeckOut(id=deck.id, name=deck.name, card_count=0)


def _get_deck(session: Session, deck_id: int) -> Deck:
    deck = session.get(Deck, deck_id)
    if deck is None:
        raise HTTPException(status_code=404, detail="Deck not found")
    return deck


@api.get("/decks/{deck_id}", response_model=DeckOut)
def get_deck(deck_id: int, session: Session = Depends(get_session)):
    deck = _get_deck(session, deck_id)
    return DeckOut(id=deck.id, name=deck.name, card_count=len(deck.cards))


@api.delete("/decks/{deck_id}", status_code=204)
def delete_deck(deck_id: int, session: Session = Depends(get_session)):
    session.delete(_get_deck(session, deck_id))
    session.commit()


# ---------- Cards ----------

@api.get("/decks/{deck_id}/cards", response_model=list[CardOut])
def list_cards(deck_id: int, session: Session = Depends(get_session)):
    return _get_deck(session, deck_id).cards


@api.post("/decks/{deck_id}/cards", response_model=CardOut, status_code=201)
def create_card(deck_id: int, body: CardIn, session: Session = Depends(get_session)):
    _get_deck(session, deck_id)
    card = Card(deck_id=deck_id, front=body.front.strip(), back=body.back.strip())
    session.add(card)
    session.commit()
    return card


def _get_card(session: Session, card_id: int) -> Card:
    card = session.get(Card, card_id)
    if card is None:
        raise HTTPException(status_code=404, detail="Card not found")
    return card


@api.put("/cards/{card_id}", response_model=CardOut)
def update_card(card_id: int, body: CardIn, session: Session = Depends(get_session)):
    card = _get_card(session, card_id)
    card.front, card.back = body.front.strip(), body.back.strip()
    session.commit()
    return card


@api.delete("/cards/{card_id}", status_code=204)
def delete_card(card_id: int, session: Session = Depends(get_session)):
    session.delete(_get_card(session, card_id))
    session.commit()


app.include_router(api)


# ---------- Frontend ----------

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
if STATIC_DIR.is_dir():
    # html=True serves index.html for "/", so the React app loads at the root URL.
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="frontend")

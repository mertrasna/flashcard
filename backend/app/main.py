"""Vokabelbuch API.

All API routes live under /api. Everything else is the React frontend, which
the Docker image copies into ./static, so one container serves both.
"""
import mimetypes
from contextlib import asynccontextmanager
from pathlib import Path

from dataclasses import dataclass
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import and_, case, delete, func, select, text
from sqlalchemy.orm import Session

from . import auth, general_decks, srs
from .csv_import import CsvError, parse_cards
from .db import get_session
from .migrate import upgrade_to_latest
from .models import Card, Deck, Level, ReviewLog, ReviewState, User
from .schemas import (
    CardIn, CardOut, ChapterOut, DeckIn, DeckOut, GeneralDeckOut, ImportIn, ImportOut, LevelOut,
    ReviewIn, ReviewOut, StudyItem, StudyOut,
)
from .security import current_user


@asynccontextmanager
async def lifespan(app: FastAPI):
    upgrade_to_latest()     # run any new database migrations first
    general_decks.sync()    # then load the built-in decks from app/content/general/
    yield


app = FastAPI(title="Vokabelbuch API", lifespan=lifespan)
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
#   general decks:  every logged-in user can read; nobody can change them in
#                   the app (they come from app/content/general/, see general_decks.py)
#   personal decks: only the owner can read or change them. Admins can't see
#                   other people's personal decks either.

MAX_PERSONAL_DECKS = 100   # per user
MAX_CARDS_PER_DECK = 2000  # so nobody can fill the database by accident


def can_read(user: User, deck: Deck) -> bool:
    return deck.kind in ("chapter", "general") or deck.owner_id == user.id


def can_edit(user: User, deck: Deck) -> bool:
    if deck.kind == "chapter":
        return user.role == "admin"
    if deck.kind == "general":
        return False  # change the CSV files in app/content/general/ instead
    return deck.owner_id == user.id


def _get_deck(session: Session, deck_id: int, user: User, edit: bool = False) -> Deck:
    deck = session.get(Deck, deck_id)
    # Someone else's personal deck answers 404, not 403, so its id doesn't leak.
    if deck is None or not can_read(user, deck):
        raise HTTPException(status_code=404, detail="Deck not found")
    if edit and not can_edit(user, deck):
        raise HTTPException(status_code=403, detail=_read_only(deck))
    return deck


def _read_only(deck: Deck) -> str:
    if deck.kind == "general":
        return "Built-in decks can't be changed in the app"
    return "Only admins can change chapter words"


def _check_room(session: Session, deck_id: int, adding: int) -> None:
    count = session.scalar(select(func.count(Card.id)).where(Card.deck_id == deck_id))
    if count + adding > MAX_CARDS_PER_DECK:
        raise HTTPException(status_code=422, detail=f"A deck can hold at most {MAX_CARDS_PER_DECK} words "
                                                    f"(this one has {count}).")


def _forget_cards(session: Session, card_ids) -> None:
    """Delete everyone's review history for these cards (before deleting the cards).

    Postgres would do this by itself (ON DELETE CASCADE), but SQLite in the
    tests doesn't enforce foreign keys, so we do it explicitly.
    """
    session.execute(delete(ReviewState).where(ReviewState.card_id.in_(card_ids)))
    session.execute(delete(ReviewLog).where(ReviewLog.card_id.in_(card_ids)))


# ---------- "Today" for the logged-in user ----------

@dataclass
class Today:
    now: datetime
    start: datetime  # local midnight, in UTC
    end: datetime    # next local midnight, in UTC


def today(x_timezone: str | None = Header(default=None)) -> Today:
    """FastAPI dependency. The page sends X-Timezone: Europe/Berlin (see api.js)."""
    now = datetime.now(timezone.utc)
    start, end = srs.today_bounds(now, srs.user_zone(x_timezone))
    return Today(now, start, end)


def deck_stats(session: Session, user: User, deck_ids: list[int], day: Today) -> dict[int, dict]:
    """For each deck: how many words, and the user's due / new / learned counts."""
    stats = {d: {"card_count": 0, "due": 0, "new": 0, "learned": 0} for d in deck_ids}
    if not deck_ids:
        return stats
    totals = session.execute(
        select(Card.deck_id, func.count(Card.id))
        .where(Card.deck_id.in_(deck_ids)).group_by(Card.deck_id)
    ).all()
    for deck_id, count in totals:
        stats[deck_id]["card_count"] = count

    one_if = lambda cond: func.coalesce(func.sum(case((cond, 1), else_=0)), 0)  # noqa: E731
    progress = session.execute(
        select(
            Card.deck_id,
            func.count(ReviewState.id),                       # cards started
            one_if(ReviewState.due < day.end),                # due today
            one_if(ReviewState.state == srs.LEARNED),         # learned
            one_if(ReviewState.created_at >= day.start),      # started today
        )
        .join(ReviewState, ReviewState.card_id == Card.id)
        .where(ReviewState.user_id == user.id, Card.deck_id.in_(deck_ids))
        .group_by(Card.deck_id)
    ).all()
    started = {d: (0, 0) for d in deck_ids}
    for deck_id, seen, due, learned, started_today in progress:
        stats[deck_id]["due"] = due
        stats[deck_id]["learned"] = learned
        started[deck_id] = (seen, started_today)
    for deck_id, (seen, started_today) in started.items():
        unseen = stats[deck_id]["card_count"] - seen
        stats[deck_id]["new"] = max(0, min(unseen, srs.NEW_CARDS_PER_DAY - started_today))
    return stats


def _deck_out(session: Session, deck: Deck, user: User, day: Today) -> DeckOut:
    return DeckOut(
        id=deck.id, name=deck.name, kind=deck.kind,
        level=deck.level.code if deck.level else None, chapter=deck.chapter,
        can_edit=can_edit(user, deck),
        **deck_stats(session, user, [deck.id], day)[deck.id],
    )


# ---------- Levels and chapters ----------

@api.get("/levels", response_model=list[LevelOut])
def list_levels(session: Session = Depends(get_session), user: User = Depends(current_user),
                day: Today = Depends(today)):
    """All levels with their 8 chapters and their general decks, word counts and the user's progress."""
    rows = session.execute(
        select(Level.code, Deck.id, Deck.kind, Deck.chapter, Deck.slug, Deck.name)
        .join(Deck, Deck.level_id == Level.id)
        .where(Deck.kind.in_(("chapter", "general")))
        .order_by(Level.position, Deck.chapter, Deck.position, Deck.id)
    ).all()
    stats = deck_stats(session, user, [r.id for r in rows], day)
    levels: dict[str, LevelOut] = {}
    for code, deck_id, kind, chapter, slug, name in rows:
        level = levels.setdefault(code, LevelOut(code=code, chapters=[], decks=[]))
        if kind == "chapter":
            level.chapters.append(ChapterOut(deck_id=deck_id, chapter=chapter, name=name, **stats[deck_id]))
        else:
            level.decks.append(GeneralDeckOut(deck_id=deck_id, slug=slug, name=name, **stats[deck_id]))
    return list(levels.values())


# ---------- Decks ----------

@api.get("/decks", response_model=list[DeckOut])
def my_decks(session: Session = Depends(get_session), user: User = Depends(current_user),
             day: Today = Depends(today)):
    """The logged-in user's personal decks."""
    decks = session.scalars(
        select(Deck).where(Deck.kind == "personal", Deck.owner_id == user.id).order_by(Deck.name, Deck.id)
    ).all()
    stats = deck_stats(session, user, [d.id for d in decks], day)
    return [DeckOut(id=d.id, name=d.name, kind=d.kind, can_edit=True, **stats[d.id]) for d in decks]


@api.post("/decks", response_model=DeckOut, status_code=201)
def create_deck(body: DeckIn, session: Session = Depends(get_session), user: User = Depends(current_user),
                day: Today = Depends(today)):
    """Create a personal deck. Chapter decks are made by migrations, not here."""
    count = session.scalar(select(func.count(Deck.id)).where(Deck.kind == "personal", Deck.owner_id == user.id))
    if count >= MAX_PERSONAL_DECKS:
        raise HTTPException(status_code=422, detail=f"You can have at most {MAX_PERSONAL_DECKS} decks.")
    deck = Deck(name=body.name.strip(), kind="personal", owner_id=user.id)
    session.add(deck)
    session.commit()
    return _deck_out(session, deck, user, day)


@api.get("/decks/{deck_id}", response_model=DeckOut)
def get_deck(deck_id: int, session: Session = Depends(get_session), user: User = Depends(current_user),
             day: Today = Depends(today)):
    return _deck_out(session, _get_deck(session, deck_id, user), user, day)


@api.put("/decks/{deck_id}", response_model=DeckOut)
def rename_deck(deck_id: int, body: DeckIn, session: Session = Depends(get_session),
                user: User = Depends(current_user), day: Today = Depends(today)):
    """Rename a personal deck, or give a chapter its textbook title (admins)."""
    deck = _get_deck(session, deck_id, user, edit=True)
    deck.name = body.name.strip()
    session.commit()
    return _deck_out(session, deck, user, day)


@api.delete("/decks/{deck_id}", status_code=204)
def delete_deck(deck_id: int, session: Session = Depends(get_session), user: User = Depends(current_user)):
    """Delete one of your personal decks with all its words and review history."""
    deck = _get_deck(session, deck_id, user, edit=True)
    if deck.kind != "personal":
        raise HTTPException(status_code=403, detail="Only personal decks can be deleted")
    _forget_cards(session, select(Card.id).where(Card.deck_id == deck.id))
    session.delete(deck)  # its cards go with it (cascade in models.py)
    session.commit()


# ---------- Cards ----------

@api.get("/decks/{deck_id}/cards", response_model=list[CardOut])
def list_cards(deck_id: int, session: Session = Depends(get_session), user: User = Depends(current_user)):
    return _get_deck(session, deck_id, user).cards


@api.post("/decks/{deck_id}/cards", response_model=CardOut, status_code=201)
def create_card(deck_id: int, body: CardIn, session: Session = Depends(get_session),
                user: User = Depends(current_user)):
    _get_deck(session, deck_id, user, edit=True)
    _check_room(session, deck_id, 1)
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
        # Replacing also resets everyone's progress on the old words.
        _forget_cards(session, select(Card.id).where(Card.deck_id == deck_id))
        replaced = session.execute(delete(Card).where(Card.deck_id == deck_id)).rowcount
    _check_room(session, deck_id, len(cards))
    session.add_all(Card(deck_id=deck_id, **c.model_dump()) for c in cards)
    session.commit()
    return ImportOut(imported=len(cards), replaced=replaced)


def _get_card(session: Session, card_id: int, user: User, edit: bool = True) -> Card:
    card = session.get(Card, card_id)
    if card is None or not can_read(user, card.deck):
        raise HTTPException(status_code=404, detail="Card not found")
    if edit and not can_edit(user, card.deck):
        raise HTTPException(status_code=403, detail=_read_only(card.deck))
    return card


@api.put("/cards/{card_id}", response_model=CardOut)
def update_card(card_id: int, body: CardIn, session: Session = Depends(get_session),
                user: User = Depends(current_user)):
    """Fixing a typo keeps everyone's progress on the card."""
    card = _get_card(session, card_id, user)
    for field, value in body.model_dump().items():
        setattr(card, field, value)
    session.commit()
    return card


@api.delete("/cards/{card_id}", status_code=204)
def delete_card(card_id: int, session: Session = Depends(get_session), user: User = Depends(current_user)):
    card = _get_card(session, card_id, user)
    _forget_cards(session, [card.id])
    session.delete(card)
    session.commit()


# ---------- Spaced repetition (Phase 4) ----------

def _kind(rs: ReviewState | None) -> str:
    if rs is None:
        return "new"
    return "review" if rs.state == srs.LEARNED else "learning"


def _study_item(card: Card, rs: ReviewState | None, now: datetime) -> StudyItem:
    return StudyItem(
        card=CardOut.model_validate(card), kind=_kind(rs),
        due=srs.as_utc(rs.due) if rs else None,
        previews=srs.previews(card.id, rs, now),
    )


@api.get("/decks/{deck_id}/study", response_model=StudyOut)
def study_queue(deck_id: int, session: Session = Depends(get_session), user: User = Depends(current_user),
                day: Today = Depends(today)):
    """Today's session for this deck: cards due today, then new cards up to the daily limit."""
    deck = _get_deck(session, deck_id, user)
    rows = session.execute(
        select(Card, ReviewState)
        .outerjoin(ReviewState, and_(ReviewState.card_id == Card.id, ReviewState.user_id == user.id))
        .where(Card.deck_id == deck.id)
        .order_by(Card.id)
    ).all()
    due = sorted(((c, rs) for c, rs in rows if rs and srs.as_utc(rs.due) < day.end),
                 key=lambda pair: pair[1].due)
    started_today = sum(1 for _, rs in rows if rs and srs.as_utc(rs.created_at) >= day.start)
    new_left = max(0, srs.NEW_CARDS_PER_DAY - started_today)
    new = [(c, None) for c, rs in rows if rs is None][:new_left]
    return StudyOut(items=[_study_item(c, rs, day.now) for c, rs in due + new])


@api.post("/cards/{card_id}/review", response_model=ReviewOut)
def review_card(card_id: int, body: ReviewIn, session: Session = Depends(get_session),
                user: User = Depends(current_user), day: Today = Depends(today)):
    """Record an answer (1 Again, 2 Hard, 3 Good, 4 Easy) and schedule the card's next review."""
    card = _get_card(session, card_id, user, edit=False)
    rs = session.scalar(select(ReviewState).where(ReviewState.user_id == user.id,
                                                  ReviewState.card_id == card.id))
    updated = srs.review(card.id, rs, body.rating, day.now)
    if rs is None:
        rs = ReviewState(user_id=user.id, card_id=card.id, reps=0, lapses=0, created_at=day.now)
        session.add(rs)
    elif rs.state == srs.LEARNED and body.rating == 1:
        rs.lapses += 1  # knew it, then forgot it
    srs.copy_into(rs, updated)
    rs.reps += 1
    session.add(ReviewLog(user_id=user.id, card_id=card.id, rating=body.rating,
                          reviewed_at=day.now, duration_ms=body.duration_ms))
    session.commit()
    again = _study_item(card, rs, day.now) if updated.due < day.end else None
    return ReviewOut(due=updated.due, interval=srs.format_interval(updated.due - day.now), again=again)


app.include_router(api)


# ---------- Frontend ----------

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
# Pages the React app draws from the address itself (not from a #hash), so a
# direct visit or a refresh has to get index.html too, not a 404.
SPA_PAGES = ("/privacy", "/terms")


# Installable app (PWA) files. Python doesn't know .webmanifest everywhere, and
# browsers want the right type. sw.js and the manifest are served with
# "no-cache" so phones pick up a new version on the next visit after a deploy.
mimetypes.add_type("application/manifest+json", ".webmanifest")
PWA_FILES = {
    "/sw.js": ("sw.js", "text/javascript"),
    "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json"),
}


def _spa_index():
    return FileResponse(STATIC_DIR / "index.html")


def _pwa_file(name: str, media_type: str):
    def serve():
        return FileResponse(
            STATIC_DIR / name, media_type=media_type, headers={"Cache-Control": "no-cache"}
        )
    return serve


if STATIC_DIR.is_dir():
    for _page in SPA_PAGES:
        app.add_api_route(_page, _spa_index, methods=["GET"], include_in_schema=False)
    for _path, (_name, _type) in PWA_FILES.items():
        app.add_api_route(_path, _pwa_file(_name, _type), methods=["GET"], include_in_schema=False)
    # html=True serves index.html for "/", so the React app loads at the root URL.
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="frontend")

"""Load the built-in general decks ("Top 100", "Familie", ...) from CSV files.

The words live in the repo, not in the database:

    app/content/general/
      A1/
        decks.json        which decks, in which order, with their names
        top-100.csv       one CSV per deck, same format as the admin import
        familie.csv       (see docs/CONTENT.md)
        ...
      A2/ ...             add a folder per level when it has decks

decks.json is a list like

    [{"slug": "top-100", "name": "Top 100", "file": "top-100.csv"}, ...]

The slug is the deck's permanent id (it's in the address, /#/A1/top-100);
don't change it once a deck is live, or the app makes a new, empty deck and
everyone's progress stays with the old one.

On every start, after the migrations, sync() makes the database match the
files. Words are matched by their German text, so:

  - a new row in a CSV becomes a new card
  - fixing the English, the grammar or the example keeps everyone's progress
  - removing a row deletes the card and everyone's progress on it
  - changing the German text counts as removing the old word and adding a new one

A deck that is no longer in decks.json is left in the database untouched, so
nobody loses progress by accident; delete it by hand if you really mean to.
"""
import json
import logging
from pathlib import Path

from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from .csv_import import parse_cards
from .db import SessionLocal
from .models import Card, Deck, Level, ReviewLog, ReviewState

log = logging.getLogger("flashcard")
CONTENT_DIR = Path(__file__).resolve().parent / "content" / "general"
FIELDS = ("back", "gender", "plural", "praeteritum", "partizip2", "example")


def load_files(content_dir: Path = CONTENT_DIR) -> dict[str, list[dict]]:
    """Read every level's decks.json and CSVs. Raises if any file is broken,
    so a bad file fails the tests (and the Jenkins build) instead of production."""
    levels = {}
    for level_dir in sorted(p for p in content_dir.iterdir() if p.is_dir()):
        entries = json.loads((level_dir / "decks.json").read_text(encoding="utf-8"))
        decks, slugs = [], set()
        for position, entry in enumerate(entries, start=1):
            slug, name, file = entry["slug"], entry["name"], entry["file"]
            if slug in slugs:
                raise ValueError(f"{level_dir.name}/decks.json: slug {slug!r} is used twice")
            if slug.isdigit():
                raise ValueError(f"{level_dir.name}/decks.json: slug {slug!r} can't be a number "
                                 "(numbers are chapters in the address)")
            slugs.add(slug)
            try:
                cards = parse_cards((level_dir / file).read_text(encoding="utf-8"))
            except ValueError as e:
                raise ValueError(f"{level_dir.name}/{file}: {e}") from e
            fronts = [c.front for c in cards]
            twice = sorted({f for f in fronts if fronts.count(f) > 1})
            if twice:
                raise ValueError(f"{level_dir.name}/{file}: these words are in the file twice: {', '.join(twice)}")
            decks.append({"slug": slug, "name": name, "position": position, "cards": cards})
        levels[level_dir.name] = decks
    return levels


def _sync_deck(session: Session, level: Level, spec: dict) -> None:
    deck = session.scalar(select(Deck).where(Deck.level_id == level.id, Deck.slug == spec["slug"]))
    if deck is None:
        deck = Deck(kind="general", level_id=level.id, slug=spec["slug"], name=spec["name"])
        session.add(deck)
        session.flush()
    deck.name, deck.position = spec["name"], spec["position"]

    existing = {c.front: c for c in session.scalars(select(Card).where(Card.deck_id == deck.id))}
    wanted = {c.front: c for c in spec["cards"]}
    gone = [c.id for front, c in existing.items() if front not in wanted]
    if gone:
        session.execute(delete(ReviewState).where(ReviewState.card_id.in_(gone)))
        session.execute(delete(ReviewLog).where(ReviewLog.card_id.in_(gone)))
        session.execute(delete(Card).where(Card.id.in_(gone)))
    for front, new in wanted.items():
        card = existing.get(front)
        if card is None:
            session.add(Card(deck_id=deck.id, **new.model_dump()))
        else:
            for field in FIELDS:
                setattr(card, field, getattr(new, field))


def sync(content_dir: Path = CONTENT_DIR) -> None:
    """Make the general decks in the database match the files. Safe to run on every start."""
    files = load_files(content_dir)
    with SessionLocal() as session:
        if session.bind.dialect.name == "postgresql":
            # If two app containers start at once, let one sync and the other wait.
            session.execute(text("SELECT pg_advisory_xact_lock(4242001)"))
        levels = {lvl.code: lvl for lvl in session.scalars(select(Level))}
        for code, decks in files.items():
            if code not in levels:
                raise ValueError(f"app/content/general/{code}: there is no level {code!r}")
            for spec in decks:
                _sync_deck(session, levels[code], spec)
        session.commit()
    log.info("General decks up to date: %s", ", ".join(f"{c} ({len(d)})" for c, d in files.items()))

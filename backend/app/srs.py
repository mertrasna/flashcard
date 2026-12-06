"""Spaced repetition with FSRS (Phase 4).

FSRS ("Free Spaced Repetition Scheduler") is the algorithm Anki uses by
default. For every card you study it keeps two numbers:

  stability   about how many days until you'd have a 90% chance of remembering it
  difficulty  how hard this card is for you, 1 ... 10

Each time you answer Again / Hard / Good / Easy it updates them and picks the
next due date, so that you see the card again just before you'd forget it.
New cards first go through short "learning steps" (1 minute, then 10 minutes)
inside the same session; after that the gaps grow to days, weeks and months.

The maths lives in the `fsrs` package; this file only translates between it
and our review_states table, and works out what "today" means for the user.
"""
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fsrs import Card as FsrsCard
from fsrs import Rating, Scheduler, State

from .models import ReviewState

# Anki's defaults. desired_retention 0.9 = schedule each card for when you'd
# still remember it 9 times out of 10. Fuzzing adds a little randomness to
# long intervals so cards learned together don't all come back on one day.
scheduler = Scheduler(desired_retention=0.9, enable_fuzzing=True)

NEW_CARDS_PER_DAY = 20   # per deck, like Anki
LEARNED = State.Review.value  # "learned" = past the learning steps


def as_utc(dt: datetime | None) -> datetime | None:
    """SQLite (tests) forgets the time zone; everything we store is UTC."""
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def to_fsrs(card_id: int, rs: ReviewState | None) -> FsrsCard:
    if rs is None:
        return FsrsCard(card_id=card_id)  # brand new: learning, step 0, due now
    return FsrsCard(
        card_id=card_id, state=State(rs.state), step=rs.step,
        stability=rs.stability, difficulty=rs.difficulty,
        due=as_utc(rs.due), last_review=as_utc(rs.last_review),
    )


def copy_into(rs: ReviewState, card: FsrsCard) -> None:
    rs.state = card.state.value
    rs.step = card.step
    rs.stability = card.stability
    rs.difficulty = card.difficulty
    rs.due = card.due
    rs.last_review = card.last_review


def review(card_id: int, rs: ReviewState | None, rating: int, now: datetime) -> FsrsCard:
    updated, _log = scheduler.review_card(to_fsrs(card_id, rs), Rating(rating), review_datetime=now)
    return updated


def previews(card_id: int, rs: ReviewState | None, now: datetime) -> dict[int, str]:
    """What each button would do, e.g. {1: "1m", 2: "6m", 3: "10m", 4: "8d"}.

    Shown on the buttons like Anki. Fuzzing makes long intervals vary a
    little, so the real interval can differ from the preview by a day or two.
    """
    card = to_fsrs(card_id, rs)
    out = {}
    for rating in Rating:
        nxt, _ = scheduler.review_card(card, rating, review_datetime=now)
        out[rating.value] = format_interval(nxt.due - now)
    return out


def format_interval(delta: timedelta) -> str:
    minutes = max(1, round(delta.total_seconds() / 60))
    if minutes < 60:
        return f"{minutes}m"
    hours = minutes / 60
    if hours < 24:
        return f"{round(hours)}h"
    days = hours / 24
    if days < 30:
        return f"{round(days)}d"
    if days < 365:
        return f"{days / 30:.1f}mo".replace(".0mo", "mo")
    return f"{days / 365:.1f}y".replace(".0y", "y")


# ---------- What "today" means ----------
#
# "Due today" and "20 new cards per day" depend on where the user is: midnight
# in Berlin isn't midnight in UTC. The page sends its time zone in an
# X-Timezone header (e.g. "Europe/Berlin"); anything unknown falls back to UTC.

def user_zone(name: str | None) -> ZoneInfo:
    try:
        return ZoneInfo(name) if name else ZoneInfo("UTC")
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def today_bounds(now: datetime, zone: ZoneInfo) -> tuple[datetime, datetime]:
    """Start and end of the user's local day, in UTC."""
    local_day = now.astimezone(zone).date()
    start = datetime.combine(local_day, time.min, tzinfo=zone)
    end = datetime.combine(local_day + timedelta(days=1), time.min, tzinfo=zone)
    return start.astimezone(timezone.utc), end.astimezone(timezone.utc)

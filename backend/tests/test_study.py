"""Phase 4: spaced repetition with FSRS."""
from datetime import datetime, timedelta, timezone

import pytest

from app import srs
from app.main import Today, app, today
from tests.test_api import CSV, HAUS, LAUFEN, chapter

AGAIN, HARD, GOOD, EASY = 1, 2, 3, 4
START = datetime(2026, 12, 7, 9, 0, tzinfo=timezone.utc)  # a Monday morning


@pytest.fixture()
def clock():
    """Lets a test move time forward: clock.now += timedelta(days=3)."""
    class Clock:
        now = START
        tz = srs.user_zone("Europe/Berlin")

    def fake_today():
        start, end = srs.today_bounds(Clock.now, Clock.tz)
        return Today(Clock.now, start, end)

    app.dependency_overrides[today] = fake_today
    yield Clock
    app.dependency_overrides.pop(today, None)


def words(n):
    return "german,english\n" + "".join(f"Wort{i},word {i}\n" for i in range(n))


def test_new_deck_shows_new_cards(client, clock):
    deck_id = client.post("/api/decks", json={"name": "d"}).json()["id"]
    client.post(f"/api/decks/{deck_id}/import", json={"csv": CSV})
    deck = client.get(f"/api/decks/{deck_id}").json()
    assert (deck["due"], deck["new"], deck["learned"]) == (0, 2, 0)

    items = client.get(f"/api/decks/{deck_id}/study").json()["items"]
    assert [i["card"]["front"] for i in items] == ["Haus", "laufen"]
    assert items[0]["kind"] == "new" and items[0]["due"] is None
    # A new card: Again 1 minute, Good 10 minutes, Easy days.
    assert items[0]["previews"]["1"] == "1m"
    assert items[0]["previews"]["3"] == "10m"
    assert items[0]["previews"]["4"].endswith("d")


def test_learning_then_review(client, clock):
    deck_id = client.post("/api/decks", json={"name": "d"}).json()["id"]
    card_id = client.post(f"/api/decks/{deck_id}/cards", json=HAUS).json()["id"]

    r = client.post(f"/api/cards/{card_id}/review", json={"rating": GOOD, "duration_ms": 4200}).json()
    assert r["interval"] == "10m"
    assert r["again"]["kind"] == "learning"  # comes back later in this session
    deck = client.get(f"/api/decks/{deck_id}").json()
    assert (deck["due"], deck["new"]) == (1, 0)

    clock.now += timedelta(minutes=10)
    r = client.post(f"/api/cards/{card_id}/review", json={"rating": GOOD}).json()
    assert r["again"] is None  # graduated: next review is on another day
    assert r["interval"].endswith("d")
    deck = client.get(f"/api/decks/{deck_id}").json()
    assert (deck["due"], deck["new"], deck["learned"]) == (0, 0, 1)
    assert client.get(f"/api/decks/{deck_id}/study").json()["items"] == []

    # Come back when it's due.
    clock.now = datetime.fromisoformat(r["due"].replace("Z", "+00:00"))
    items = client.get(f"/api/decks/{deck_id}/study").json()["items"]
    assert [i["kind"] for i in items] == ["review"]


def test_forgetting_counts_a_lapse(client, clock):
    from app.db import SessionLocal
    from app.models import ReviewLog, ReviewState

    deck_id = client.post("/api/decks", json={"name": "d"}).json()["id"]
    card_id = client.post(f"/api/decks/{deck_id}/cards", json=HAUS).json()["id"]
    client.post(f"/api/cards/{card_id}/review", json={"rating": EASY})  # straight to review
    clock.now += timedelta(days=30)
    r = client.post(f"/api/cards/{card_id}/review", json={"rating": AGAIN}).json()
    assert r["again"]["kind"] == "learning"  # relearning, back in 10 minutes
    with SessionLocal() as db:
        rs = db.query(ReviewState).one()
        assert (rs.reps, rs.lapses, rs.state) == (2, 1, 3)
        assert [log.rating for log in db.query(ReviewLog).order_by(ReviewLog.id)] == [EASY, AGAIN]


def test_new_cards_per_day_limit(client, clock):
    deck_id = client.post("/api/decks", json={"name": "d"}).json()["id"]
    client.post(f"/api/decks/{deck_id}/import", json={"csv": words(25)})
    items = client.get(f"/api/decks/{deck_id}/study").json()["items"]
    assert len(items) == 20

    for item in items[:5]:
        client.post(f"/api/cards/{item['card']['id']}/review", json={"rating": GOOD})
    deck = client.get(f"/api/decks/{deck_id}").json()
    assert (deck["due"], deck["new"]) == (5, 15)  # 5 in learning, 15 new left today
    items = client.get(f"/api/decks/{deck_id}/study").json()["items"]
    assert [i["kind"] for i in items] == ["learning"] * 5 + ["new"] * 15

    clock.now += timedelta(days=1)  # a new day: 20 more allowed, 20 unseen left
    assert client.get(f"/api/decks/{deck_id}").json()["new"] == 20


def test_day_follows_users_time_zone(client, clock):
    """23:30 in Berlin and 00:30 the next day are different days for the new-card limit."""
    deck_id = client.post("/api/decks", json={"name": "d"}).json()["id"]
    client.post(f"/api/decks/{deck_id}/import", json={"csv": words(30)})
    clock.now = datetime(2026, 12, 7, 22, 30, tzinfo=timezone.utc)  # 23:30 Berlin
    for item in client.get(f"/api/decks/{deck_id}/study").json()["items"]:
        client.post(f"/api/cards/{item['card']['id']}/review", json={"rating": GOOD})
    assert client.get(f"/api/decks/{deck_id}").json()["new"] == 0
    clock.now += timedelta(hours=1)  # 00:30 Berlin, but still 23:30 in UTC
    assert client.get(f"/api/decks/{deck_id}").json()["new"] == 10


def test_progress_is_per_user_on_shared_chapters(admin, clock):
    deck_id = chapter(admin, "A2", 1)
    admin.post(f"/api/decks/{deck_id}/import", json={"csv": CSV})
    card_id = admin.get(f"/api/decks/{deck_id}/cards").json()[0]["id"]
    admin.post(f"/api/cards/{card_id}/review", json={"rating": EASY})
    a2 = admin.get("/api/levels").json()[1]["chapters"][0]
    assert (a2["card_count"], a2["learned"], a2["new"]) == (2, 1, 1)

    admin.post("/api/auth/logout")
    admin.post("/api/auth/signup", json={"email": "learner@example.com", "password": "correct horse"})
    a2 = admin.get("/api/levels").json()[1]["chapters"][0]
    assert (a2["card_count"], a2["learned"], a2["new"]) == (2, 0, 2)  # learners can study chapters
    assert admin.post(f"/api/cards/{card_id}/review", json={"rating": GOOD}).status_code == 200


def test_editing_keeps_progress_deleting_forgets_it(client, clock):
    deck_id = client.post("/api/decks", json={"name": "d"}).json()["id"]
    card_id = client.post(f"/api/decks/{deck_id}/cards", json=HAUS).json()["id"]
    client.post(f"/api/decks/{deck_id}/cards", json=LAUFEN)
    client.post(f"/api/cards/{card_id}/review", json={"rating": EASY})
    client.put(f"/api/cards/{card_id}", json={**HAUS, "back": "home"})
    assert client.get(f"/api/decks/{deck_id}").json()["learned"] == 1
    client.delete(f"/api/cards/{card_id}")
    assert client.get(f"/api/decks/{deck_id}").json()["learned"] == 0


def test_rating_must_be_1_to_4(client, clock):
    deck_id = client.post("/api/decks", json={"name": "d"}).json()["id"]
    card_id = client.post(f"/api/decks/{deck_id}/cards", json=HAUS).json()["id"]
    assert client.post(f"/api/cards/{card_id}/review", json={"rating": 0}).status_code == 422
    assert client.post(f"/api/cards/{card_id}/review", json={"rating": 5}).status_code == 422
    assert client.post("/api/cards/999999999/review", json={"rating": 3}).status_code == 404


def test_unknown_time_zone_falls_back_to_utc(client):
    r = client.get("/api/levels", headers={"X-Timezone": "Mars/Olympus"})
    assert r.status_code == 200


@pytest.mark.parametrize("delta,label", [
    (timedelta(seconds=20), "1m"), (timedelta(minutes=10), "10m"), (timedelta(hours=5), "5h"),
    (timedelta(days=3), "3d"), (timedelta(days=60), "2mo"), (timedelta(days=500), "1.4y"),
])
def test_interval_labels(delta, label):
    assert srs.format_interval(delta) == label

"""Built-in general decks ("Top 100", "Familie", ...) loaded from app/content/general/."""
import json

import pytest

from app import general_decks
from app.db import SessionLocal
from app.models import Card, Deck, ReviewState


def a1(client):
    return next(l for l in client.get("/api/levels").json() if l["code"] == "A1")


def test_shipped_files_are_valid():
    # Every CSV parses with the import rules, no duplicate words, no duplicate slugs.
    levels = general_decks.load_files()
    assert "A1" in levels
    slugs = [d["slug"] for d in levels["A1"]]
    assert slugs[:3] == ["top-100", "top-101-300", "ki-favorites"]
    top = {d["slug"]: d for d in levels["A1"]}
    assert len(top["top-100"]["cards"]) == 100
    assert len(top["top-101-300"]["cards"]) == 200
    # The two Top decks don't repeat words, so nobody studies a word twice.
    first = {c.front for c in top["top-100"]["cards"]}
    assert not first & {c.front for c in top["top-101-300"]["cards"]}


def test_a2_does_not_repeat_a1_words():
    levels = general_decks.load_files()
    words = lambda code: {c.front for d in levels[code] for c in d["cards"]}  # noqa: E731
    assert words("A2") and not words("A1") & words("A2")


def test_levels_list_general_decks_next_to_chapters(client):
    level = a1(client)
    assert len(level["chapters"]) == 8
    names = [d["name"] for d in level["decks"]]
    assert names[:2] == ["Top 100", "Top 101–300"]
    top = level["decks"][0]
    assert top["slug"] == "top-100" and top["card_count"] == 100 and top["new"] > 0
    # Levels without content have no general decks yet.
    c2 = next(l for l in client.get("/api/levels").json() if l["code"] == "C2")
    assert c2["decks"] == []
    a2 = next(l for l in client.get("/api/levels").json() if l["code"] == "A2")
    assert a2["decks"][0]["slug"] == "top-301-500" and a2["decks"][0]["card_count"] == 200


def test_everyone_can_study_general_decks(client):
    deck_id = a1(client)["decks"][0]["deck_id"]
    deck = client.get(f"/api/decks/{deck_id}").json()
    assert deck["kind"] == "general" and deck["level"] == "A1" and deck["can_edit"] is False
    items = client.get(f"/api/decks/{deck_id}/study").json()["items"]
    assert items
    r = client.post(f"/api/cards/{items[0]['card']['id']}/review", json={"rating": 3})
    assert r.status_code == 200


def test_nobody_can_change_general_decks_in_the_app(admin):
    deck_id = a1(admin)["decks"][0]["deck_id"]
    card_id = admin.get(f"/api/decks/{deck_id}/cards").json()[0]["id"]
    assert admin.post(f"/api/decks/{deck_id}/cards", json={"front": "x", "back": "y"}).status_code == 403
    assert admin.post(f"/api/decks/{deck_id}/import", json={"csv": "german,english\nx,y"}).status_code == 403
    assert admin.put(f"/api/decks/{deck_id}", json={"name": "Mine now"}).status_code == 403
    assert admin.delete(f"/api/decks/{deck_id}").status_code == 403
    assert admin.put(f"/api/cards/{card_id}", json={"front": "x", "back": "y"}).status_code == 403
    assert admin.delete(f"/api/cards/{card_id}").status_code == 403


def write_level(root, decks):
    level = root / "A1"
    level.mkdir(parents=True, exist_ok=True)
    (level / "decks.json").write_text(json.dumps(
        [{"slug": slug, "name": name, "file": f"{slug}.csv"} for slug, name, _ in decks]))
    for slug, _, csv in decks:
        (level / f"{slug}.csv").write_text(csv)


def test_sync_keeps_progress_on_fixed_words(client, tmp_path):
    write_level(tmp_path, [("test", "Test", "german,english\nHaus,house\nMaus,mouse\n")])
    general_decks.sync(tmp_path)
    deck_id = next(d for d in a1(client)["decks"] if d["slug"] == "test")["deck_id"]
    haus = next(c for c in client.get(f"/api/decks/{deck_id}/cards").json() if c["front"] == "Haus")
    client.post(f"/api/cards/{haus['id']}/review", json={"rating": 3})

    # Fix a translation, drop Maus, add Katze, rename the deck. Running twice changes nothing more.
    write_level(tmp_path, [("test", "Test deck", "german,english,gender\nHaus,house / home,das\nKatze,cat,die\n")])
    general_decks.sync(tmp_path)
    general_decks.sync(tmp_path)

    deck = next(d for d in a1(client)["decks"] if d["slug"] == "test")
    assert deck["deck_id"] == deck_id and deck["name"] == "Test deck" and deck["card_count"] == 2
    cards = {c["front"]: c for c in client.get(f"/api/decks/{deck_id}/cards").json()}
    assert set(cards) == {"Haus", "Katze"}
    assert cards["Haus"]["id"] == haus["id"] and cards["Haus"]["back"] == "house / home"
    assert cards["Haus"]["gender"] == "das"
    with SessionLocal() as db:
        assert db.query(Card).filter(Card.deck_id == deck_id).count() == 2
        # The review of Haus survived the sync.
        assert db.query(ReviewState).filter(ReviewState.card_id == haus["id"]).count() == 1


def test_broken_files_are_refused(tmp_path):
    write_level(tmp_path, [("bad", "Bad", "german,english,gender\nHaus,house,dsa\n")])
    with pytest.raises(ValueError, match="bad.csv"):
        general_decks.load_files(tmp_path)
    write_level(tmp_path, [("twice", "Twice", "german,english\nHaus,house\nHaus,home\n")])
    (tmp_path / "A1" / "bad.csv").unlink()
    with pytest.raises(ValueError, match="twice"):
        general_decks.load_files(tmp_path)
    write_level(tmp_path, [("3", "Number", "german,english\nHaus,house\n")])
    with pytest.raises(ValueError, match="number"):
        general_decks.load_files(tmp_path)


def test_chapters_still_work(admin):
    level = a1(admin)
    chapter = level["chapters"][0]["deck_id"]
    assert admin.post(f"/api/decks/{chapter}/cards", json={"front": "Haus", "back": "house"}).status_code == 201
    with SessionLocal() as db:
        assert db.get(Deck, chapter).kind == "chapter"

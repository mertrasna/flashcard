"""Phase 3: personal decks, private to their owner."""
from app import main
from tests.test_api import CSV, HAUS, LAUFEN, chapter


def switch_user(c, email):
    c.post("/api/auth/logout")
    r = c.post("/api/auth/signup", json={"email": email, "password": "correct horse"})
    assert r.status_code == 201


def test_create_rename_and_delete_own_deck(client):
    assert client.get("/api/decks").json() == []
    r = client.post("/api/decks", json={"name": "  Verbs from the radio "})
    assert r.status_code == 201
    deck = r.json()
    assert deck["name"] == "Verbs from the radio" and deck["kind"] == "personal"
    assert deck["can_edit"] is True and deck["level"] is None

    r = client.put(f"/api/decks/{deck['id']}", json={"name": "Radio verbs"})
    assert r.json()["name"] == "Radio verbs"
    assert [d["name"] for d in client.get("/api/decks").json()] == ["Radio verbs"]

    card = client.post(f"/api/decks/{deck['id']}/cards", json=HAUS).json()
    client.post(f"/api/cards/{card['id']}/review", json={"rating": 3})

    assert client.delete(f"/api/decks/{deck['id']}").status_code == 204
    assert client.get("/api/decks").json() == []
    assert client.get(f"/api/decks/{deck['id']}").status_code == 404
    assert client.put(f"/api/cards/{card['id']}", json=HAUS).status_code == 404


def test_owner_edits_cards_and_imports_csv(client):
    deck_id = client.post("/api/decks", json={"name": "Mine"}).json()["id"]
    card = client.post(f"/api/decks/{deck_id}/cards", json=HAUS).json()
    r = client.put(f"/api/cards/{card['id']}", json={**HAUS, "back": "home"})
    assert r.json()["back"] == "home"
    client.post(f"/api/decks/{deck_id}/cards", json=LAUFEN)

    r = client.post(f"/api/decks/{deck_id}/import", json={"csv": CSV, "replace": True})
    assert r.json() == {"imported": 2, "replaced": 2}
    assert client.get(f"/api/decks/{deck_id}").json()["card_count"] == 2
    first = client.get(f"/api/decks/{deck_id}/cards").json()[0]
    assert client.delete(f"/api/cards/{first['id']}").status_code == 204


def test_other_users_cannot_see_or_touch_it(client):
    deck_id = client.post("/api/decks", json={"name": "Secret"}).json()["id"]
    card_id = client.post(f"/api/decks/{deck_id}/cards", json=HAUS).json()["id"]

    switch_user(client, "someone@example.com")
    assert client.get("/api/decks").json() == []
    for method, url, body in [
        ("GET", f"/api/decks/{deck_id}", None),
        ("GET", f"/api/decks/{deck_id}/cards", None),
        ("GET", f"/api/decks/{deck_id}/study", None),
        ("PUT", f"/api/decks/{deck_id}", {"name": "mine now"}),
        ("DELETE", f"/api/decks/{deck_id}", None),
        ("POST", f"/api/decks/{deck_id}/cards", HAUS),
        ("POST", f"/api/decks/{deck_id}/import", {"csv": CSV}),
        ("PUT", f"/api/cards/{card_id}", HAUS),
        ("DELETE", f"/api/cards/{card_id}", None),
        ("POST", f"/api/cards/{card_id}/review", {"rating": 3}),
    ]:
        assert client.request(method, url, json=body).status_code == 404, (method, url)


def test_admins_cannot_see_personal_decks_either(admin):
    deck_id = admin.post("/api/decks", json={"name": "Teacher's own"}).json()["id"]
    switch_user(admin, "learner@example.com")
    learner_deck = admin.post("/api/decks", json={"name": "Learner's"}).json()["id"]

    admin.post("/api/auth/logout")
    admin.post("/api/auth/login", json={"email": "teacher@example.com", "password": "correct horse"})
    assert admin.get(f"/api/decks/{learner_deck}").status_code == 404
    assert [d["id"] for d in admin.get("/api/decks").json()] == [deck_id]


def test_chapter_decks_cannot_be_deleted_or_created_as_personal(admin, client=None):
    deck_id = chapter(admin)
    assert admin.delete(f"/api/decks/{deck_id}").status_code == 403
    assert len(admin.get("/api/levels").json()[0]["chapters"]) == 8
    # A new deck is always personal, whatever the request says.
    r = admin.post("/api/decks", json={"name": "x", "kind": "chapter"})
    assert r.json()["kind"] == "personal"


def test_limits(client, monkeypatch):
    monkeypatch.setattr(main, "MAX_PERSONAL_DECKS", 2)
    monkeypatch.setattr(main, "MAX_CARDS_PER_DECK", 3)
    deck_id = client.post("/api/decks", json={"name": "a"}).json()["id"]
    client.post("/api/decks", json={"name": "b"})
    assert client.post("/api/decks", json={"name": "c"}).status_code == 422

    assert client.post(f"/api/decks/{deck_id}/import", json={"csv": CSV}).status_code == 200
    assert client.post(f"/api/decks/{deck_id}/cards", json=HAUS).status_code == 201
    r = client.post(f"/api/decks/{deck_id}/cards", json=HAUS)
    assert r.status_code == 422 and "at most 3" in r.json()["detail"]
    assert client.post(f"/api/decks/{deck_id}/import", json={"csv": CSV}).status_code == 422
    # Replacing frees the room first.
    assert client.post(f"/api/decks/{deck_id}/import", json={"csv": CSV, "replace": True}).status_code == 200


def test_empty_name_rejected(client):
    assert client.post("/api/decks", json={"name": ""}).status_code == 422

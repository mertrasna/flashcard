def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_create_and_list_decks(client):
    r = client.post("/api/decks", json={"name": "Spanish"})
    assert r.status_code == 201
    deck = r.json()
    assert deck["name"] == "Spanish"
    assert deck["card_count"] == 0

    r = client.get("/api/decks")
    assert [d["name"] for d in r.json()] == ["Spanish"]


def test_deck_name_is_required(client):
    r = client.post("/api/decks", json={"name": ""})
    assert r.status_code == 422


def test_cards_crud(client):
    deck_id = client.post("/api/decks", json={"name": "Capitals"}).json()["id"]

    r = client.post(f"/api/decks/{deck_id}/cards", json={"front": "France", "back": "Paris"})
    assert r.status_code == 201
    card_id = r.json()["id"]

    r = client.put(f"/api/cards/{card_id}", json={"front": "France", "back": "Paris!"})
    assert r.json()["back"] == "Paris!"

    cards = client.get(f"/api/decks/{deck_id}/cards").json()
    assert len(cards) == 1
    assert client.get("/api/decks").json()[0]["card_count"] == 1

    assert client.delete(f"/api/cards/{card_id}").status_code == 204
    assert client.get(f"/api/decks/{deck_id}/cards").json() == []


def test_deleting_deck_deletes_its_cards(client):
    deck_id = client.post("/api/decks", json={"name": "Temp"}).json()["id"]
    client.post(f"/api/decks/{deck_id}/cards", json={"front": "a", "back": "b"})

    assert client.delete(f"/api/decks/{deck_id}").status_code == 204
    assert client.get(f"/api/decks/{deck_id}").status_code == 404


def test_missing_deck_returns_404(client):
    assert client.get("/api/decks/999/cards").status_code == 404
    r = client.post("/api/decks/999/cards", json={"front": "a", "back": "b"})
    assert r.status_code == 404

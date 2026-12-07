from sqlalchemy import text

from app.db import engine
from app.migrate import upgrade_to_latest


def chapter(c, level="A1", n=1):
    """The deck id of a level's chapter."""
    levels = {lv["code"]: lv for lv in c.get("/api/levels").json()}
    return levels[level]["chapters"][n - 1]["deck_id"]


HAUS = {"front": "Haus", "back": "house", "gender": "das", "plural": "Häuser",
        "example": "Das Haus ist groß."}
LAUFEN = {"front": "laufen", "back": "to run", "praeteritum": "lief", "partizip2": "ist gelaufen"}


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_six_levels_with_eight_chapters(client):
    levels = client.get("/api/levels").json()
    assert [lv["code"] for lv in levels] == ["A1", "A2", "B1", "B2", "C1", "C2"]
    for lv in levels:
        assert [c["chapter"] for c in lv["chapters"]] == list(range(1, 9))
        assert all(c["card_count"] == 0 for c in lv["chapters"])
    assert levels[2]["chapters"][3]["name"] == "Kapitel 4"


def test_admin_adds_edits_and_deletes_words(admin):
    deck_id = chapter(admin, "B1", 3)
    assert admin.get(f"/api/decks/{deck_id}").json()["can_edit"] is True

    r = admin.post(f"/api/decks/{deck_id}/cards", json=HAUS)
    assert r.status_code == 201
    card = r.json()
    assert card["gender"] == "das" and card["plural"] == "Häuser"

    r = admin.put(f"/api/cards/{card['id']}", json={**HAUS, "back": "house, building", "plural": ""})
    assert r.json()["back"] == "house, building"
    assert r.json()["plural"] is None  # blank optional fields are stored as empty

    r = admin.post(f"/api/decks/{deck_id}/cards", json=LAUFEN)
    assert r.json()["praeteritum"] == "lief" and r.json()["partizip2"] == "ist gelaufen"
    assert r.json()["gender"] is None

    assert admin.get(f"/api/decks/{deck_id}").json()["card_count"] == 2
    levels = {lv["code"]: lv for lv in admin.get("/api/levels").json()}
    assert levels["B1"]["chapters"][2]["card_count"] == 2

    assert admin.delete(f"/api/cards/{card['id']}").status_code == 204
    assert len(admin.get(f"/api/decks/{deck_id}/cards").json()) == 1


def test_admin_renames_chapter(admin):
    deck_id = chapter(admin)
    r = admin.put(f"/api/decks/{deck_id}", json={"name": "Kapitel 1: Hallo!"})
    assert r.json()["name"] == "Kapitel 1: Hallo!"


def test_gender_must_be_der_die_das(admin):
    deck_id = chapter(admin)
    r = admin.post(f"/api/decks/{deck_id}/cards", json={**HAUS, "gender": "dem"})
    assert r.status_code == 422
    r = admin.post(f"/api/decks/{deck_id}/cards", json={**HAUS, "gender": "Das"})
    assert r.json()["gender"] == "das"


def test_regular_user_can_read_but_not_change(admin):
    deck_id = chapter(admin)
    card_id = admin.post(f"/api/decks/{deck_id}/cards", json=HAUS).json()["id"]
    admin.post("/api/auth/logout")

    learner = admin
    learner.post("/api/auth/signup", json={"email": "learner@example.com", "password": "correct horse"})
    assert learner.get(f"/api/decks/{deck_id}").json()["can_edit"] is False
    assert [c["front"] for c in learner.get(f"/api/decks/{deck_id}/cards").json()] == ["Haus"]

    assert learner.post(f"/api/decks/{deck_id}/cards", json=HAUS).status_code == 403
    assert learner.put(f"/api/cards/{card_id}", json=HAUS).status_code == 403
    assert learner.delete(f"/api/cards/{card_id}").status_code == 403
    assert learner.put(f"/api/decks/{deck_id}", json={"name": "x"}).status_code == 403
    r = learner.post(f"/api/decks/{deck_id}/import", json={"csv": "german,english\na,b"})
    assert r.status_code == 403
    assert len(learner.get(f"/api/decks/{deck_id}/cards").json()) == 1


def test_missing_deck_returns_404(admin):
    assert admin.get("/api/decks/999999999/cards").status_code == 404
    assert admin.post("/api/decks/999999999/cards", json=HAUS).status_code == 404
    assert admin.put("/api/cards/999999999", json=HAUS).status_code == 404


def test_personal_deck_is_private(client):
    # Phase 3 will create these through the API; for now insert one directly.
    with engine.begin() as db:
        db.execute(text("INSERT INTO decks (name, kind, owner_id, created_at) "
                        "VALUES ('someone else', 'personal', 999, CURRENT_TIMESTAMP)"))
        deck_id = db.execute(text("SELECT id FROM decks WHERE kind = 'personal'")).scalar()
    assert client.get(f"/api/decks/{deck_id}").status_code == 404
    assert all(c["deck_id"] != deck_id for lv in client.get("/api/levels").json() for c in lv["chapters"])


# ---------- CSV import ----------

CSV = """german,english,gender,plural,praeteritum,partizip2,example
Haus,house,das,Häuser,,,Das Haus ist groß.
laufen,to run,,,lief,ist gelaufen,"Ich laufe, du läufst."
"""


def test_csv_import(admin):
    deck_id = chapter(admin, "A2", 5)
    r = admin.post(f"/api/decks/{deck_id}/import", json={"csv": CSV})
    assert r.status_code == 200
    assert r.json() == {"imported": 2, "replaced": 0}
    cards = admin.get(f"/api/decks/{deck_id}/cards").json()
    assert cards[0]["front"] == "Haus" and cards[0]["gender"] == "das" and cards[0]["praeteritum"] is None
    assert cards[1]["partizip2"] == "ist gelaufen"
    assert cards[1]["example"] == "Ich laufe, du läufst."


def test_csv_import_appends_or_replaces(admin):
    deck_id = chapter(admin)
    admin.post(f"/api/decks/{deck_id}/import", json={"csv": CSV})
    admin.post(f"/api/decks/{deck_id}/import", json={"csv": CSV})
    assert len(admin.get(f"/api/decks/{deck_id}/cards").json()) == 4

    r = admin.post(f"/api/decks/{deck_id}/import", json={"csv": "german,english\nKatze,cat\n", "replace": True})
    assert r.json() == {"imported": 1, "replaced": 4}
    assert [c["front"] for c in admin.get(f"/api/decks/{deck_id}/cards").json()] == ["Katze"]


def test_csv_import_minimal_and_excel_style(admin):
    deck_id = chapter(admin)
    # Byte-order mark, semicolons (European Excel), German header names, blank line.
    text_ = "﻿Deutsch;Englisch;Artikel\nHund;dog;der\n\nKatze;cat;die\n"
    r = admin.post(f"/api/decks/{deck_id}/import", json={"csv": text_})
    assert r.json()["imported"] == 2
    assert admin.get(f"/api/decks/{deck_id}/cards").json()[0]["gender"] == "der"


def test_csv_import_rejects_bad_file_entirely(admin):
    deck_id = chapter(admin)
    bad = "german,english,gender\nHaus,house,das\n,dog,\nKatze,cat,dem\n"
    r = admin.post(f"/api/decks/{deck_id}/import", json={"csv": bad})
    assert r.status_code == 422
    assert r.json()["detail"] == [
        "Line 3: german is empty.",
        "Line 4: gender must be der, die, das or empty.",
    ]
    assert admin.get(f"/api/decks/{deck_id}/cards").json() == []  # nothing imported


def test_csv_import_header_errors(admin):
    deck_id = chapter(admin)
    r = admin.post(f"/api/decks/{deck_id}/import", json={"csv": "german,englsh\nHaus,house\n"})
    detail = r.json()["detail"]
    assert "Unknown column(s): englsh" in detail[0]
    assert "Missing required column(s): english." in detail[1]
    r = admin.post(f"/api/decks/{deck_id}/import", json={"csv": ""})
    assert r.json()["detail"] == ["The file is empty."]


# ---------- Migrations ----------

def test_migrations_upgrade_a_pre_alembic_database(anon):
    """Like the Azure database today: tables made by create_all, no alembic_version."""
    with engine.begin() as db:
        db.execute(text("DROP TABLE review_logs"))
        db.execute(text("DROP TABLE review_states"))
        db.execute(text("DROP TABLE cards"))
        db.execute(text("DROP TABLE decks"))
        db.execute(text("DROP TABLE levels"))
        db.execute(text("DROP TABLE alembic_version"))
        db.execute(text("CREATE TABLE decks (id INTEGER PRIMARY KEY, name VARCHAR(200) NOT NULL, "
                        "created_at DATETIME NOT NULL)"))
        db.execute(text("CREATE TABLE cards (id INTEGER PRIMARY KEY, deck_id INTEGER NOT NULL "
                        "REFERENCES decks(id) ON DELETE CASCADE, front TEXT NOT NULL, back TEXT NOT NULL, "
                        "created_at DATETIME NOT NULL)"))
        db.execute(text("INSERT INTO decks VALUES (1, 'old deck', CURRENT_TIMESTAMP)"))
        db.execute(text("INSERT INTO cards VALUES (1, 1, 'a', 'b', CURRENT_TIMESTAMP)"))

    upgrade_to_latest()
    upgrade_to_latest()  # running again changes nothing

    with engine.connect() as db:
        assert db.execute(text("SELECT version_num FROM alembic_version")).scalar() == "0004"
        assert db.execute(text("SELECT COUNT(*) FROM cards")).scalar() == 0
        assert db.execute(text("SELECT COUNT(*) FROM decks WHERE kind = 'chapter'")).scalar() == 48
        assert db.execute(text("SELECT COUNT(*) FROM decks WHERE name = 'old deck'")).scalar() == 0

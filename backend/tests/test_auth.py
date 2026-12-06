import pytest

from app import auth

PASSWORD = "correct horse"


def signup(c, email="a@example.com", password=PASSWORD):
    return c.post("/api/auth/signup", json={"email": email, "password": password})


def login(c, email="a@example.com", password=PASSWORD):
    return c.post("/api/auth/login", json={"email": email, "password": password})


def test_api_needs_login(anon):
    assert anon.get("/api/levels").status_code == 401
    assert anon.post("/api/decks/1/cards", json={"front": "a", "back": "b"}).status_code == 401
    assert anon.get("/api/auth/me").status_code == 401
    assert anon.get("/api/health").status_code == 200  # health stays public


def test_signup_logs_you_in(anon):
    r = signup(anon, email="Mixed@Example.com")
    assert r.status_code == 201
    assert r.json()["email"] == "mixed@example.com"
    assert r.json()["role"] == "user"
    assert "password" not in str(r.json())
    assert anon.get("/api/auth/me").json()["email"] == "mixed@example.com"
    assert anon.get("/api/levels").status_code == 200


def test_cookie_is_httponly(anon):
    r = signup(anon)
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie


def test_password_is_hashed(anon):
    from app.db import SessionLocal
    from app.models import User

    signup(anon)
    with SessionLocal() as db:
        stored = db.query(User).one().password_hash
    assert PASSWORD not in stored and stored.startswith("$argon2id$")


def test_duplicate_email_rejected(anon):
    signup(anon)
    assert signup(anon, email="A@example.com").status_code == 409


@pytest.mark.parametrize("body", [
    {"email": "not-an-email", "password": PASSWORD},
    {"email": "a@example.com", "password": "short"},
])
def test_signup_validation(anon, body):
    assert anon.post("/api/auth/signup", json=body).status_code == 422


def test_logout_then_login(anon):
    signup(anon)
    assert anon.post("/api/auth/logout").status_code == 204
    assert anon.get("/api/levels").status_code == 401

    r = login(anon, password="wrong password")
    assert r.status_code == 401
    assert r.json()["detail"] == "Wrong email or password"
    assert login(anon, email="nobody@example.com").json()["detail"] == "Wrong email or password"

    assert login(anon).status_code == 200
    assert anon.get("/api/levels").status_code == 200


def test_stolen_cookie_dies_on_logout(anon):
    signup(anon)
    token = anon.cookies.get("session")
    anon.post("/api/auth/logout")
    anon.cookies.set("session", token)  # replay the old cookie
    assert anon.get("/api/auth/me").status_code == 401


def test_admin_email_signup_is_not_admin(anon):
    # Anyone could type the admin's email; only Google-verified gets admin.
    assert signup(anon, email="admin@example.com").json()["role"] == "user"


def test_wrong_passwords_are_rate_limited(anon):
    signup(anon)
    anon.post("/api/auth/logout")
    for _ in range(5):
        assert login(anon, password="wrong password").status_code == 401
    r = login(anon)  # even the right password must wait now
    assert r.status_code == 429
    assert r.headers["retry-after"] == "900"


def test_ip_rate_limit(anon):
    for i in range(30):
        login(anon, email=f"user{i}@example.com")
    assert signup(anon, email="new@example.com").status_code == 429


# ---------- Google ----------

def google_flow(c, monkeypatch, **claims):
    claims = {"iss": "https://accounts.google.com", "aud": "test-client-id", "exp": 9999999999,
              "sub": "google-123", "email": "g@example.com", "email_verified": True, **claims}
    monkeypatch.setattr(auth, "exchange_code", lambda code: claims)
    r = c.get("/api/auth/google/login", follow_redirects=False)
    assert r.status_code == 307
    assert r.headers["location"].startswith("https://accounts.google.com/")
    state = c.cookies.get("oauth_state")
    return c.get(f"/api/auth/google/callback?code=abc&state={state}", follow_redirects=False)


def test_google_signin_creates_user(anon, monkeypatch):
    r = google_flow(anon, monkeypatch)
    assert r.status_code == 303 and r.headers["location"] == "/"
    assert anon.get("/api/auth/me").json()["email"] == "g@example.com"


def test_google_admin(anon, monkeypatch):
    google_flow(anon, monkeypatch, email="Admin@example.com")
    assert anon.get("/api/auth/me").json()["role"] == "admin"


def test_google_rejects_bad_state(anon, monkeypatch):
    monkeypatch.setattr(auth, "exchange_code", lambda code: pytest.fail("must not be called"))
    anon.get("/api/auth/google/login", follow_redirects=False)
    r = anon.get("/api/auth/google/callback?code=abc&state=forged", follow_redirects=False)
    assert "login_error" in r.headers["location"]
    assert anon.get("/api/auth/me").status_code == 401


@pytest.mark.parametrize("claims", [
    {"aud": "someone-elses-app"},
    {"iss": "https://evil.example"},
    {"exp": 1},
    {"email_verified": False},
])
def test_google_rejects_bad_tokens(anon, monkeypatch, claims):
    r = google_flow(anon, monkeypatch, **claims)
    assert "login_error" in r.headers["location"]
    assert anon.get("/api/auth/me").status_code == 401


def test_google_takes_over_unverified_password_account(anon, monkeypatch):
    # An attacker pre-registers the victim's email with a password...
    signup(anon, email="g@example.com")
    anon.post("/api/auth/logout")
    # ...then the real owner signs in with Google: same account, password removed.
    google_flow(anon, monkeypatch)
    assert anon.get("/api/auth/me").status_code == 200
    anon.post("/api/auth/logout")
    assert login(anon, email="g@example.com").status_code == 401


def test_ip_limit_uses_last_forwarded_address(anon):
    # A made-up first entry doesn't give a fresh limit; the balancer's last entry counts.
    for i in range(30):
        anon.post("/api/auth/login", json={"email": f"u{i}@example.com", "password": PASSWORD},
                  headers={"X-Forwarded-For": f"10.0.0.{i}, 203.0.113.9"})
    r = anon.post("/api/auth/login", json={"email": "z@example.com", "password": PASSWORD},
                  headers={"X-Forwarded-For": "1.2.3.4, 203.0.113.9"})
    assert r.status_code == 429

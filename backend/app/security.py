"""Passwords, login sessions, rate limiting and the "must be logged in" check."""
import hashlib
import secrets
import time
from collections import defaultdict, deque
from datetime import timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from . import config
from .db import get_session
from .models import LoginSession, User, utcnow

SESSION_COOKIE = "session"

# ---------- Passwords ----------

# argon2id with the library's recommended settings. The hash string includes
# the salt and settings, so we can raise them later without breaking old logins.
_hasher = PasswordHasher()

# Used when the email doesn't exist, so a wrong email takes as long as a wrong
# password. Otherwise an attacker could time responses to find real accounts.
_DUMMY_HASH = _hasher.hash("not-a-real-password")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    if password_hash is None:  # unknown email, or a Google-only account
        try:
            _hasher.verify(_DUMMY_HASH, password)  # same work, result ignored
        except VerificationError:
            pass
        return False
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


# ---------- Sessions ----------

def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def start_session(db: Session, response: Response, user: User) -> None:
    """Log the user in: store a new session and give the browser its cookie."""
    token = secrets.token_urlsafe(32)  # 256 bits from the OS's secure random source
    db.add(LoginSession(
        token_hash=_hash_token(token),
        user_id=user.id,
        expires_at=utcnow() + timedelta(days=config.SESSION_DAYS),
    ))
    db.commit()
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=config.SESSION_DAYS * 24 * 3600,
        httponly=True,   # JavaScript can't read it, so an XSS bug can't steal it
        secure=config.COOKIE_SECURE,
        samesite="lax",  # not sent on cross-site POSTs, which blocks CSRF
        path="/",
    )


def end_session(db: Session, request: Request, response: Response) -> None:
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        db.execute(delete(LoginSession).where(LoginSession.token_hash == _hash_token(token)))
        db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")


def optional_user(request: Request, db: Session = Depends(get_session)) -> User | None:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    return db.execute(
        select(User)
        .join(LoginSession, LoginSession.user_id == User.id)
        .where(LoginSession.token_hash == _hash_token(token), LoginSession.expires_at > utcnow())
    ).scalar_one_or_none()


def current_user(user: User | None = Depends(optional_user)) -> User:
    """Dependency for routes that need a logged-in user."""
    if user is None:
        raise HTTPException(status_code=401, detail="Not logged in")
    return user


def admin_user(user: User = Depends(current_user)) -> User:
    """Dependency for admin-only routes (used from Phase 2 for chapter decks)."""
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Admins only")
    return user


# ---------- Rate limiting ----------

class RateLimiter:
    """Allows at most `limit` hits per key within `window` seconds.

    Kept in memory, which is fine while the Container App runs one replica
    (max_replicas = 1). With several replicas each would count separately,
    and we'd move this to the database or Redis.
    """

    def __init__(self, limit: int, window: float):
        self.limit, self.window = limit, window
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def _recent(self, key: str) -> deque[float]:
        hits, cutoff = self._hits[key], time.monotonic() - self.window
        while hits and hits[0] < cutoff:
            hits.popleft()
        return hits

    def blocked(self, key: str) -> bool:
        return len(self._recent(key)) >= self.limit

    def hit(self, key: str) -> None:
        self._recent(key).append(time.monotonic())

    def clear(self, key: str | None = None) -> None:
        if key is None:
            self._hits.clear()
        else:
            self._hits.pop(key, None)


# Wrong passwords for one account: 5 per 15 minutes, then wait.
failed_logins_per_email = RateLimiter(limit=5, window=15 * 60)
# Any login/sign-up attempts from one IP address: 30 per 15 minutes.
attempts_per_ip = RateLimiter(limit=30, window=15 * 60)


def client_ip(request: Request) -> str:
    """The visitor's IP address.

    On Azure every request arrives through Container Apps' load balancer, so
    request.client is the balancer, not the visitor. The balancer appends the
    real address to the end of X-Forwarded-For. We take the LAST entry: anything
    before it was sent by the visitor and could be made up to dodge the limit.
    """
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[-1].strip()
    return request.client.host if request.client else "unknown"


def too_many_attempts() -> HTTPException:
    return HTTPException(
        status_code=429,
        detail="Too many attempts. Please wait 15 minutes and try again.",
        headers={"Retry-After": "900"},
    )

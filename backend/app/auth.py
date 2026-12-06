"""Sign-up, login, logout and "Sign in with Google".

Email + password:
  POST /api/auth/signup   create an account and log in
  POST /api/auth/login    log in
  POST /api/auth/logout   log out
  GET  /api/auth/me       who is logged in (401 if nobody)

Google (the OAuth 2.0 "authorization code" flow):
  1. GET /api/auth/google/login sends the browser to Google with a random
     "state" value, which we also put in a short-lived cookie.
  2. The person picks their Google account; Google sends the browser back to
     /api/auth/google/callback?code=...&state=...
  3. We check state matches the cookie (so nobody else can start the flow for
     you), then swap the one-time code for the person's identity by calling
     Google directly with our client secret.
"""
import base64
import json
import secrets
import time
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import config
from .db import get_session
from .models import User
from .schemas import LoginIn, SignupIn, UserOut
from .security import (
    attempts_per_ip,
    client_ip,
    current_user,
    end_session,
    failed_logins_per_email,
    hash_password,
    start_session,
    too_many_attempts,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_ISSUERS = {"https://accounts.google.com", "accounts.google.com"}
STATE_COOKIE = "oauth_state"
CALLBACK_PATH = "/api/auth/google/callback"


def _apply_admin_rule(user: User) -> None:
    # Admin only for a Google-verified address, never for a plain sign-up.
    if config.ADMIN_EMAIL and user.email_verified and user.email == config.ADMIN_EMAIL:
        user.role = "admin"


@router.get("/config")
def auth_config():
    """Lets the frontend know whether to show the Google button."""
    return {"google_enabled": config.GOOGLE_ENABLED}


@router.post("/signup", response_model=UserOut, status_code=201)
def signup(body: SignupIn, request: Request, response: Response, db: Session = Depends(get_session)):
    ip = client_ip(request)
    if attempts_per_ip.blocked(ip):
        raise too_many_attempts()
    attempts_per_ip.hit(ip)

    user = User(email=body.email.lower(), password_hash=hash_password(body.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="An account with this email already exists")
    start_session(db, response, user)
    return user


@router.post("/login", response_model=UserOut)
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_session)):
    ip, email = client_ip(request), body.email.lower()
    if attempts_per_ip.blocked(ip) or failed_logins_per_email.blocked(email):
        raise too_many_attempts()
    attempts_per_ip.hit(ip)

    user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if not verify_password(body.password, user.password_hash if user else None):
        failed_logins_per_email.hit(email)
        # Same message whether the email or the password was wrong.
        raise HTTPException(status_code=401, detail="Wrong email or password")

    failed_logins_per_email.clear(email)
    start_session(db, response, user)
    return user


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_session)):
    end_session(db, request, response)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user


# ---------- Google ----------

@router.get("/google/login")
def google_login():
    if not config.GOOGLE_ENABLED:
        raise HTTPException(status_code=404, detail="Google sign-in is not configured")
    state = secrets.token_urlsafe(32)
    params = {
        "client_id": config.GOOGLE_CLIENT_ID,
        "redirect_uri": config.PUBLIC_URL + CALLBACK_PATH,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "prompt": "select_account",
    }
    response = RedirectResponse(f"{GOOGLE_AUTH_URL}?{urlencode(params)}")
    response.set_cookie(
        STATE_COOKIE, state, max_age=600, httponly=True,
        secure=config.COOKIE_SECURE, samesite="lax", path="/api/auth/google",
    )
    return response


def exchange_code(code: str) -> dict:
    """Swap Google's one-time code for the person's identity claims.

    We get the ID token straight from Google over HTTPS, authenticated with our
    client secret, so OpenID Connect lets us trust it without checking its
    signature. We still check who it was issued by and for.
    """
    r = httpx.post(GOOGLE_TOKEN_URL, data={
        "code": code,
        "client_id": config.GOOGLE_CLIENT_ID,
        "client_secret": config.GOOGLE_CLIENT_SECRET,
        "redirect_uri": config.PUBLIC_URL + CALLBACK_PATH,
        "grant_type": "authorization_code",
    }, timeout=10)
    r.raise_for_status()
    payload = r.json()["id_token"].split(".")[1]
    return json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))


def _fail(reason: str) -> RedirectResponse:
    # Back to the app, which shows a friendly message for ?login_error=...
    return RedirectResponse(f"/?{urlencode({'login_error': reason})}", status_code=303)


@router.get("/google/callback")
def google_callback(request: Request, code: str = "", state: str = "", error: str = "",
                    db: Session = Depends(get_session)):
    if not config.GOOGLE_ENABLED:
        raise HTTPException(status_code=404, detail="Google sign-in is not configured")
    expected = request.cookies.get(STATE_COOKIE)
    if error or not code or not expected or not secrets.compare_digest(state, expected):
        return _fail("google")

    try:
        claims = exchange_code(code)
    except (httpx.HTTPError, KeyError, IndexError, ValueError):
        return _fail("google")
    if (claims.get("iss") not in GOOGLE_ISSUERS
            or claims.get("aud") != config.GOOGLE_CLIENT_ID
            or claims.get("exp", 0) < time.time()
            or not claims.get("sub") or not claims.get("email")):
        return _fail("google")
    if not claims.get("email_verified"):
        return _fail("unverified")

    sub, email = claims["sub"], claims["email"].lower()
    user = db.execute(select(User).where(User.google_sub == sub)).scalar_one_or_none()
    if user is None:
        user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
        if user is None:
            user = User(email=email)
            db.add(user)
        elif not user.email_verified:
            # Someone signed up with this email using a password, but never
            # proved they own it. Google just proved *this* person does, so we
            # remove that password in case it was set by someone else.
            user.password_hash = None
        user.google_sub = sub
    user.email_verified = True
    _apply_admin_rule(user)
    db.commit()

    response = RedirectResponse("/", status_code=303)
    response.delete_cookie(STATE_COOKIE, path="/api/auth/google")
    start_session(db, response, user)
    return response

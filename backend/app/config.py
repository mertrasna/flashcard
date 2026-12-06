"""Settings read from environment variables.

Nothing secret has a default here: secrets come from .env locally and from
Container App secrets on Azure (set by Terraform).
"""
import os


def _bool(name: str, default: bool) -> bool:
    return os.environ.get(name, str(default)).strip().lower() in {"1", "true", "yes"}


# The address people use to reach the app. Google sends users back to
# PUBLIC_URL + /api/auth/google/callback, so it must match exactly what you
# registered in Google Cloud.
PUBLIC_URL = os.environ.get("PUBLIC_URL", "http://localhost:8000").rstrip("/")

# Who becomes admin. Only granted once Google has confirmed the address belongs
# to you (see auth.py), so nobody can claim admin by signing up with your email.
ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "").strip().lower()

# Google sign-in is switched off until both values are set.
GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "")
GOOGLE_ENABLED = bool(GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET)

# "Secure" cookies are only sent over HTTPS. Keep this on in production.
# docker-compose turns it off because http://localhost is plain HTTP.
COOKIE_SECURE = _bool("COOKIE_SECURE", True)

SESSION_DAYS = int(os.environ.get("SESSION_DAYS", "30"))

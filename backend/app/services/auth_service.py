"""User registration and login."""
from __future__ import annotations

import logging
import uuid

from ..config import settings
from ..database import db, utcnow
from ..models import AuthResponse, LoginRequest, RegisterRequest, UserOut
from ..security import create_access_token, hash_password, verify_password

logger = logging.getLogger(__name__)


class AuthError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def register(payload: RegisterRequest) -> AuthResponse:
    user_id = uuid.uuid4().hex
    now = utcnow()
    try:
        password_hash = hash_password(payload.password)
    except ValueError as exc:
        raise AuthError("Password is too long.") from exc
    try:
        with db() as conn:
            exists = conn.execute("SELECT 1 FROM users WHERE email = ?", (payload.email,)).fetchone()
            if exists:
                raise AuthError("An account with this email already exists. Sign in instead.", 409)
            conn.execute(
                "INSERT INTO users (id, name, email, password_hash, created_at) VALUES (?, ?, ?, ?, ?)",
                (user_id, payload.name, payload.email, password_hash, now),
            )
    except AuthError:
        raise
    except Exception as exc:
        logger.exception("Registration failed")
        raise AuthError("Could not create the account. Try again.", 500) from exc

    user = UserOut(id=user_id, name=payload.name, email=payload.email, created_at=now)
    return AuthResponse(access_token=create_access_token(user_id), user=user)


def delete_account(user_id: str) -> None:
    """Delete a user and all of their documents, vectors, chats and messages."""
    with db() as conn:
        exists = conn.execute("SELECT 1 FROM users WHERE id = ?", (user_id,)).fetchone()
    if exists is None:
        raise AuthError("Account not found.", 404)

    # Remove document files and vectors first.
    from . import document_service

    for doc in document_service.list_documents(user_id):
        document_service.delete_document(doc["id"], user_id)

    # Remove chats (messages cascade via foreign keys).
    with db() as conn:
        conn.execute("DELETE FROM chats WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM users WHERE id = ?", (user_id,))


def login(payload: LoginRequest) -> AuthResponse:
    with db() as conn:
        row = conn.execute("SELECT * FROM users WHERE email = ?", (payload.email,)).fetchone()
    if row is None:
        raise AuthError("Incorrect email or password.", 401)
    if not row["password_hash"]:
        # Account was created with Google sign-in and has no password.
        raise AuthError("This account uses Google sign-in. Use Continue with Google to sign in.", 401)
    if not verify_password(payload.password, row["password_hash"]):
        raise AuthError("Incorrect email or password.", 401)
    user = UserOut(id=row["id"], name=row["name"], email=row["email"], created_at=row["created_at"])
    return AuthResponse(access_token=create_access_token(row["id"]), user=user)


def google_verify_id_token(id_token: str) -> dict:
    """Verify a Google ID token and return its payload.

    Uses the public JWKs from Google's OAuth 2.0 keys endpoint, so no client secret is required.
    Raises AuthError if the token is invalid, expired, or does not match the configured client ID.
    """
    from jose import jwt

    if not settings.google_configured:
        raise AuthError("Google sign-in is not configured.", 501)
    if not id_token:
        raise AuthError("No token was provided.", 400)

    import json
    import time
    from urllib.request import urlopen

    from jose import JWTError, jwk as jwk_module

    header = jwt.get_unverified_header(id_token)
    kid = header.get("kid")
    if not kid:
        raise AuthError("The token is missing its key id.", 400)
    algorithm = header.get("alg", "RS256")
    if algorithm not in ("RS256", "RS384", "RS512"):
        raise AuthError("The token uses an unsupported algorithm.", 401)

    # Fetch Google's public keys.
    try:
        with urlopen("https://www.googleapis.com/oauth2/v3/certs", timeout=15) as resp:
            certs = json.loads(resp.read().decode())
    except Exception as exc:
        logger.exception("Could not fetch Google JWKs")
        raise AuthError("Could not verify the token. Try again.", 502) from exc

    keys = certs.get("keys", [])
    key = next((k for k in keys if k.get("kid") == kid), None)
    if key is None:
        raise AuthError("The token's key id is not recognised.", 401)

    # Verify signature and expiry, and check audience and issuer.
    try:
        public_key = jwk_module.construct(key, algorithm)
        payload = jwt.decode(
            id_token,
            public_key,
            algorithms=[algorithm],
            audience=settings.google_client_id,
        )
    except JWTError as exc:
        logger.exception("Token verification failed")
        raise AuthError("Could not verify the Google token.", 401) from exc
    except Exception as exc:
        logger.exception("Unexpected error during Google token verification")
        raise AuthError("Could not verify the token. Try again.", 500) from exc

    issuer = payload.get("iss", "")
    if issuer not in ("accounts.google.com", "https://accounts.google.com"):
        raise AuthError("The token was not issued by Google.", 401)
    if payload.get("exp", 0) < int(time.time()):
        raise AuthError("The token has expired.", 401)
    google_sub = payload.get("sub", "")
    if not google_sub:
        raise AuthError("The token did not include a Google account id.", 400)

    email = (payload.get("email") or "").strip().lower()
    if not email:
        raise AuthError("The token did not include an email address.", 400)
    if payload.get("email_verified") is False:
        raise AuthError("The Google email address is not verified.", 401)

    name = (payload.get("name") or email.split("@")[0]).strip()
    picture = payload.get("picture") or ""

    return {
        "email": email,
        "name": name,
        "google_sub": google_sub,
        "picture": picture,
        "payload": payload,
    }


def google_login(google_data: dict) -> AuthResponse:
    """Find or create a user from verified Google OAuth data, then issue a token."""
    email = google_data["email"]
    name = google_data["name"]
    google_sub = google_data["google_sub"]

    with db() as conn:
        row = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()

    if row is not None:
        # Existing user: accept only if the Google sub matches (prevents account hijack).
        linked_sub = row["google_sub"]
        if linked_sub and linked_sub != google_sub:
            raise AuthError("This email is already linked to a different Google account.", 409)
        if not linked_sub:
            # First Google sign-in for an existing email/password account: link the Google account.
            with db() as conn:
                conn.execute("UPDATE users SET google_sub = ? WHERE id = ?", (google_sub, row["id"]))
        user = UserOut(id=row["id"], name=row["name"], email=row["email"], created_at=row["created_at"])
        return AuthResponse(access_token=create_access_token(row["id"]), user=user)

    # New user: create an account without a password.
    user_id = uuid.uuid4().hex
    now = utcnow()
    try:
        with db() as conn:
            existing = conn.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone()
            if existing:
                raise AuthError("An account with this email already exists. Sign in instead.", 409)
            conn.execute(
                "INSERT INTO users (id, name, email, google_sub, created_at) VALUES (?, ?, ?, ?, ?)",
                (user_id, name, email, google_sub, now),
            )
    except AuthError:
        raise
    except Exception as exc:
        logger.exception("Google registration failed")
        raise AuthError("Could not create the account. Try again.", 500) from exc

    user = UserOut(id=user_id, name=name, email=email, created_at=now)
    return AuthResponse(access_token=create_access_token(user_id), user=user)

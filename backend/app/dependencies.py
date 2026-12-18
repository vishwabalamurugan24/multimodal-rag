"""Shared FastAPI dependencies."""
from __future__ import annotations

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .database import db
from .security import TokenError, decode_access_token

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict:
    # Authentication is disabled; return a default anonymous user.
    # Ensure the default user exists in the database.
    default_id = "anonymous"
    with db() as conn:
        row = conn.execute(
            "SELECT id, name, email, created_at FROM users WHERE id = ?", (default_id,)
        ).fetchone()
        if row is None:
            from .database import utcnow
            conn.execute(
                "INSERT INTO users (id, name, email, password_hash, google_sub, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (default_id, "User", "anonymous@local", None, None, utcnow()),
            )
            row = conn.execute(
                "SELECT id, name, email, created_at FROM users WHERE id = ?", (default_id,)
            ).fetchone()
    return dict(row)

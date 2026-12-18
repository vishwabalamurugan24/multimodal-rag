"""Tests for Google sign-in user logic and the users-table migration (no Google network calls)."""
import sqlite3

import pytest

from app.config import settings
from app.database import SCHEMA, _migrate_users_table, db, init_db, utcnow
from app.models import LoginRequest, RegisterRequest
from app.services import auth_service
from app.services.auth_service import AuthError


@pytest.fixture
def fresh_db(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    init_db()
    return tmp_path


def _google_data(email="asha@example.com", name="Asha Rao", sub="google-sub-1"):
    return {"email": email, "name": name, "google_sub": sub, "picture": "", "payload": {}}


def test_google_login_creates_new_user(fresh_db):
    result = auth_service.google_login(_google_data())

    assert result.access_token
    assert result.user.email == "asha@example.com"
    assert result.user.name == "Asha Rao"

    with db() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (result.user.id,)).fetchone()
    assert row is not None
    assert row["google_sub"] == "google-sub-1"
    assert row["password_hash"] is None


def test_google_login_reuses_account_on_second_sign_in(fresh_db):
    first = auth_service.google_login(_google_data())
    second = auth_service.google_login(_google_data())

    assert second.user.id == first.user.id
    with db() as conn:
        count = conn.execute("SELECT COUNT(*) FROM users WHERE email = ?", ("asha@example.com",)).fetchone()[0]
    assert count == 1


def test_google_only_user_cannot_login_with_password(fresh_db):
    """A user who signed in only with Google has no password and must get a clean 401."""
    created = auth_service.google_login(_google_data())

    with pytest.raises(AuthError) as exc_info:
        auth_service.login(LoginRequest(email="asha@example.com", password="any-password1"))

    assert exc_info.value.status_code == 401
    assert "Google sign-in" in exc_info.value.message
    # No token must be issued.
    assert created.access_token


def test_google_only_password_login_returns_401_over_http(fresh_db):
    from fastapi.testclient import TestClient

    from app.main import app

    auth_service.google_login(_google_data())

    with TestClient(app) as client:
        response = client.post(
            "/api/auth/login",
            json={"email": "asha@example.com", "password": "any-password1"},
        )

    assert response.status_code == 401
    assert "Google sign-in" in response.json()["detail"]


def test_google_login_links_existing_email_account(fresh_db):
    registered = auth_service.register(
        RegisterRequest(name="Asha Rao", email="asha@example.com", password="strongpass1")
    )

    linked = auth_service.google_login(_google_data())

    assert linked.user.id == registered.user.id
    with db() as conn:
        row = conn.execute("SELECT google_sub, password_hash FROM users WHERE id = ?", (registered.user.id,)).fetchone()
    assert row["google_sub"] == "google-sub-1"
    assert row["password_hash"] is not None  # password sign-in still works

    # The password login must still succeed after linking.
    login = auth_service.login(LoginRequest(email="asha@example.com", password="strongpass1"))
    assert login.user.id == registered.user.id


def test_google_login_rejects_mismatched_google_sub(fresh_db):
    auth_service.google_login(_google_data(sub="google-sub-1"))

    with pytest.raises(AuthError) as exc_info:
        auth_service.google_login(_google_data(sub="google-sub-2"))

    assert exc_info.value.status_code == 409
    assert "different Google account" in exc_info.value.message
    with db() as conn:
        row = conn.execute("SELECT google_sub FROM users WHERE email = ?", ("asha@example.com",)).fetchone()
    assert row["google_sub"] == "google-sub-1"


def test_migration_rebuilds_old_users_table(tmp_path, monkeypatch):
    """Old databases have password_hash NOT NULL and no google_sub column."""
    old_db = tmp_path / "app.db"
    now = utcnow()
    conn = sqlite3.connect(old_db)
    # Old users table: no google_sub, and password_hash is required.
    conn.executescript(
        """
        CREATE TABLE users (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        """
    )
    conn.executescript(SCHEMA)
    conn.execute(
        "INSERT INTO users (id, name, email, password_hash, created_at) VALUES (?, ?, ?, ?, ?)",
        ("user-1", "Old User", "old@example.com", "hash-1", now),
    )
    conn.execute(
        "INSERT INTO documents (id, user_id, filename, file_type, size_bytes, status, page_count, "
        "chunk_count, error, metadata_json, created_at, updated_at) "
        "VALUES ('doc-1', 'user-1', 'policy.pdf', 'pdf', 10, 'ready', 1, 0, NULL, '{}', ?, ?)",
        (now, now),
    )
    conn.commit()
    conn.close()

    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    init_db()

    with db() as conn:
        columns = {row["name"]: row for row in conn.execute("PRAGMA table_info(users)")}
        users = conn.execute("SELECT * FROM users").fetchall()
        documents = conn.execute("SELECT * FROM documents").fetchall()
        fk_errors = conn.execute("PRAGMA foreign_key_check").fetchall()

    assert "google_sub" in columns
    assert columns["password_hash"]["notnull"] == 0
    assert len(users) == 1
    assert users[0]["email"] == "old@example.com"
    assert users[0]["password_hash"] == "hash-1"
    assert users[0]["google_sub"] is None
    assert len(documents) == 1
    assert fk_errors == []

    # Running init_db again is a no-op and Google sign-in works on the migrated database.
    init_db()
    result = auth_service.google_login(_google_data())
    with db() as conn:
        row = conn.execute("SELECT google_sub, password_hash FROM users WHERE id = ?", (result.user.id,)).fetchone()
    assert row["google_sub"] == "google-sub-1"
    assert row["password_hash"] is None


def test_migration_is_noop_on_current_schema(fresh_db):
    with db() as conn:
        columns = {row["name"]: row for row in conn.execute("PRAGMA table_info(users)")}
        _migrate_users_table(conn)

    assert "google_sub" in columns
    assert columns["password_hash"]["notnull"] == 0

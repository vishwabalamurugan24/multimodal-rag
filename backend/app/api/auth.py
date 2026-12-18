"""Authentication routes."""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, status

from ..config import settings
from ..dependencies import get_current_user
from ..models import AuthResponse, LoginRequest, RegisterRequest, UserOut
from ..services import auth_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.get("/google/login", include_in_schema=False)
def google_login_redirect() -> dict:
    """Return the Google OAuth authorization URL for the frontend to redirect to."""
    if not settings.google_configured:
        raise HTTPException(status_code=501, detail="Google sign-in is not configured.")
    auth_endpoint = "https://accounts.google.com/o/oauth2/v2/auth"
    params = (
        ("client_id", settings.google_client_id),
        ("redirect_uri", settings.google_redirect_uri),
        ("response_type", "code"),
        ("scope", settings.google_scope),
        ("access_type", "offline"),
        ("prompt", "consent"),
    )
    from urllib.parse import urlencode

    return {"url": f"{auth_endpoint}?{urlencode(params)}"}


@router.get("/google/callback", include_in_schema=False)
def google_callback(code: str | None = None, error: str | None = None) -> dict:
    """Exchange the Google authorization code for tokens and return a session payload.

    The frontend calls this from its own callback page using a server-side proxy so the
    client secret never leaves the backend.
    """
    if error:
        raise HTTPException(status_code=400, detail=f"Google sign-in was cancelled: {error}")
    if not code:
        raise HTTPException(status_code=400, detail="No authorization code was provided.")
    if not settings.google_configured:
        raise HTTPException(status_code=501, detail="Google sign-in is not configured.")

    import json
    from urllib.parse import urlencode
    from urllib.request import Request, urlopen

    token_endpoint = "https://oauth2.googleapis.com/token"
    token_payload = {
        "code": code,
        "client_id": settings.google_client_id,
        "client_secret": settings.google_client_secret,
        "redirect_uri": settings.google_redirect_uri,
        "grant_type": "authorization_code",
    }
    try:
        req = Request(
            token_endpoint,
            data=urlencode(token_payload).encode(),
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        with urlopen(req, timeout=15) as resp:
            token_data = json.loads(resp.read().decode())
    except Exception as exc:
        logger.exception("Google token exchange failed")
        raise HTTPException(status_code=502, detail="Could not exchange the Google code. Try again.") from exc

    id_token = token_data.get("id_token") or token_data.get("assertion") or ""
    if not id_token:
        raise HTTPException(status_code=400, detail="Google did not return an identity token.")

    try:
        google_data = auth_service.google_verify_id_token(id_token)
    except auth_service.AuthError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    result = auth_service.google_login(google_data)
    return {"access_token": result.access_token, "user": result.user.model_dump()}


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest) -> AuthResponse:
    try:
        return auth_service.register(payload)
    except auth_service.AuthError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest) -> AuthResponse:
    try:
        return auth_service.login(payload)
    except auth_service.AuthError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get("/me", response_model=UserOut)
def me(user: dict = Depends(get_current_user)) -> UserOut:
    return UserOut(**user)


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def delete_me(user: dict = Depends(get_current_user)) -> None:
    try:
        auth_service.delete_account(user["id"])
    except auth_service.AuthError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

"""Authentication: Google OAuth (Authlib) with a dev-login fallback.

Internal tool → a signed session cookie and a ``@opus.pro`` domain allowlist. When no
OAuth client is configured (local dev), ``/auth/dev-login`` issues a session directly.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse

from seo_core.config import get_settings

from .deps import current_user
from .schemas import MeOut

router = APIRouter(prefix="/auth", tags=["auth"])


def _oauth():
    from authlib.integrations.starlette_client import OAuth

    settings = get_settings()
    oauth = OAuth()
    oauth.register(
        name="google",
        client_id=settings.google_oauth_client_id,
        client_secret=settings.google_oauth_client_secret,
        server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
        client_kwargs={"scope": "openid email profile"},
    )
    return oauth


@router.get("/login")
async def login(request: Request):
    settings = get_settings()
    if not settings.google_oauth_client_id:
        raise HTTPException(400, "OAuth not configured; use POST /auth/dev-login in development.")
    redirect_uri = request.url_for("auth_callback")
    return await _oauth().google.authorize_redirect(request, redirect_uri)


@router.get("/callback", name="auth_callback")
async def callback(request: Request):
    token = await _oauth().google.authorize_access_token(request)
    userinfo = token.get("userinfo") or {}
    email = (userinfo.get("email") or "").lower()
    settings = get_settings()
    if not email.endswith("@" + settings.auth_allowed_domain):
        raise HTTPException(403, f"Only @{settings.auth_allowed_domain} accounts are allowed.")
    request.session["user"] = email
    return RedirectResponse(url="/")


@router.post("/dev-login")
async def dev_login(request: Request, email: str | None = None):
    settings = get_settings()
    if settings.google_oauth_client_id:
        raise HTTPException(400, "Dev login is disabled when OAuth is configured.")
    request.session["user"] = (email or next(iter(settings.admin_emails), "dev@opus.pro")).lower()
    return {"user": request.session["user"]}


@router.post("/logout")
async def logout(request: Request):
    request.session.pop("user", None)
    return {"ok": True}


@router.get("/me", response_model=MeOut)
async def me(user: str = Depends(current_user)) -> MeOut:
    return MeOut(user=user, is_admin=user.lower() in get_settings().admin_emails)

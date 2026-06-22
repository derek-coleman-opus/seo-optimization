"""FastAPI dependencies: DB session, current user, admin guard."""

from __future__ import annotations

from collections.abc import AsyncIterator

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from seo_core.config import Settings, get_settings
from seo_core.db.base import get_sessionmaker


async def get_session() -> AsyncIterator[AsyncSession]:
    maker = get_sessionmaker()
    async with maker() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


def settings_dep() -> Settings:
    return get_settings()


def current_user(request: Request) -> str:
    """Resolve the acting user from the session cookie.

    In dev (no Google OAuth configured) we fall back to the first admin email so the
    dashboard is usable locally; in prod an authenticated session is required.
    """
    user = request.session.get("user")
    if user:
        return user
    s = get_settings()
    if not s.google_oauth_client_id:
        return next(iter(s.admin_emails), "dev@opus.pro")
    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")


def require_admin(user: str = Depends(current_user)) -> str:
    if user.lower() not in get_settings().admin_emails:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admin access required")
    return user

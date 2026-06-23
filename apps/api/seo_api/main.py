"""FastAPI application factory."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware

from seo_core.config import get_settings

from . import auth
from .routers import admin, flags, optimize, queue, suggestions


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="SEO Optimization API", version="0.1.0")

    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.session_secret,
        same_site="lax",
        https_only=False,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(auth.router)
    app.include_router(queue.router)
    app.include_router(flags.router)
    app.include_router(suggestions.router)
    app.include_router(suggestions.router_pages)
    app.include_router(optimize.router)
    app.include_router(admin.router)

    @app.get("/healthz", tags=["health"])
    async def healthz() -> dict:
        return {"status": "ok"}

    return app


app = create_app()

# API image — applies migrations on startup, then serves FastAPI.
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app
ENV PYTHONUNBUFFERED=1 UV_LINK_MODE=copy

# Workspace metadata first (better layer caching), then sources.
COPY pyproject.toml ./
COPY packages/core/pyproject.toml ./packages/core/
COPY apps/api/pyproject.toml ./apps/api/
COPY apps/worker/pyproject.toml ./apps/worker/
COPY packages ./packages
COPY apps ./apps
COPY migrations ./migrations
COPY alembic.ini ./

RUN uv sync --no-dev

EXPOSE 8000
CMD ["sh", "-c", "uv run alembic upgrade head && uv run uvicorn seo_api.main:app --host 0.0.0.0 --port 8000"]

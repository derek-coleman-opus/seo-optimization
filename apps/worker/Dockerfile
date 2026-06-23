# Worker image — runs the APScheduler process (ingestion / flagging / suggestions).
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app
ENV PYTHONUNBUFFERED=1 UV_LINK_MODE=copy

COPY pyproject.toml ./
COPY packages/core/pyproject.toml ./packages/core/
COPY apps/api/pyproject.toml ./apps/api/
COPY apps/worker/pyproject.toml ./apps/worker/
COPY packages ./packages
COPY apps ./apps

RUN uv sync --no-dev

CMD ["uv", "run", "python", "-m", "seo_worker.scheduler"]

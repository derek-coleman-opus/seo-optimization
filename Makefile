.PHONY: help install up down logs migrate seed test lint typecheck \
        run-flagging gen-suggestions ingest smoke-claude frontend-dev fmt

help:
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

install:  ## Install all Python deps + frontend deps
	uv sync --all-extras --dev
	cd frontend && npm install

up:  ## Start the full stack (postgres, api, worker, frontend)
	docker compose up -d --build

down:  ## Stop the stack
	docker compose down

logs:  ## Tail stack logs
	docker compose logs -f

migrate:  ## Apply DB migrations
	uv run alembic upgrade head

seed:  ## Load the demo dataset (pages + crafted metric history)
	uv run python -m seo_worker.scripts.seed

test:  ## Run the unit + contract test suite (no live network)
	uv run pytest -q

test-db:  ## Run integration tests that require a live Postgres (DB_TESTS=1)
	DB_TESTS=1 uv run pytest -q tests/db tests/e2e

lint:  ## Lint
	uv run ruff check .

fmt:  ## Format
	uv run ruff format . && uv run ruff check --fix .

typecheck:  ## Type-check the backend
	uv run mypy packages/core/seo_core apps/api/seo_api apps/worker/seo_worker

ingest:  ## Run all ingestion jobs once (inventory + metrics + rankings)
	uv run python -m seo_worker.cli ingest-all

run-flagging:  ## Run the flagging pass once
	uv run python -m seo_worker.cli run-flagging

gen-suggestions:  ## Generate suggestions for open flags above the score cutoff (mockable)
	uv run python -m seo_worker.cli generate-suggestions

smoke-claude:  ## Live smoke test: one real Anthropic batch over a few seeded pages
	uv run python -m seo_worker.cli smoke-claude

frontend-dev:  ## Run the Vite dev server
	cd frontend && npm run dev

# SEO Content Optimization System

A **human-in-the-loop** system that finds existing pages on `opus.pro` that are decaying or
due for a refresh, generates concrete optimization suggestions with Claude, and routes them to
the content/SEO team for review. It does **not** create net-new content.

## What it does

1. **Ingests** four sources and joins them on a canonical URL:
   - **Google Search Console** — clicks, impressions, CTR, average position (by page and by query)
   - **GA4** — sessions, engaged sessions, conversions (by page path)
   - **Webflow** — page/CMS inventory + publish / last-updated dates
   - **Semrush** — keyword rankings, position changes, estimated traffic
2. **Flags** pages on two axes (automatic + cheap — no LLM/SERP spend):
   - **Refresh cadence** — published / last-updated ~30 / 60 / 90 / 180 days ago
   - **Decay** — losing organic traffic and/or losing search rankings over trailing windows
3. **Scores** each flag with a composite priority that surfaces *"high historical value, now
   declining"* pages first.
4. **Optimizes selected pages on demand** (the expensive step — never site-wide). For the pages
   you pick, it researches the **top-10 competitors (DataForSEO)** — organic results,
   People-Also-Ask, related searches, competitor headings/word-count — then has **Claude** produce
   **SEO + AEO** suggestions: title/meta, content gaps, **key takeaways, FAQs, image suggestions
   (alt/placement), quality data points with sources, and schema markup**. A **cost estimate** is
   shown before anything is spent, and SERP research is cached to avoid repeat calls.
5. **Reviews** in a dashboard — approve / edit / dismiss with full audit history.
6. **Stages approved content to Webflow** — pushes the title, meta, and an appended AEO section to
   the CMS item **without publishing** (a human publishes in Webflow).

## Architecture

```
Webflow  ─┐
GSC      ─┤  ingestion (idempotent upserts)   ┌─ flagging (rules → score → reconcile)
GA4      ─┤ ───────────────────────────────►  ┤
Semrush  ─┘  → metric_daily / query_metric_daily└─ suggestions (Claude Batch + caching)
                                                         │
                          FastAPI REST  ◄──────── Postgres ────────►  React review dashboard
```

- `packages/core/seo_core` — **framework-free** domain library (URL normalization, flagging
  math, scoring, reconciliation, suggestion assembly). No FastAPI / no DB / no network at import
  time; unit-testable in isolation.
- `apps/api` — FastAPI REST API + Google OAuth.
- `apps/worker` — APScheduler jobs (ingestion, flagging, suggestion generation) + a CLI.
- `frontend` — React + Vite review dashboard.

See [`docs/`](docs) for the data model and flagging-engine details, and the implementation plan
in the repository history.

## Quick start

```bash
# 1. Install
make install

# 2. Configure
cp .env.example .env        # fill in credentials (or leave blank to run against fixtures)

# 3. Bring up Postgres + apply migrations
docker compose up -d postgres
make migrate

# 4. Load the demo dataset and detect pages to optimize (cheap, automatic)
make seed
make run-flagging

# 5. Optimize selected pages on demand (research + AEO). Offline uses fixtures + a mock
#    Claude unless DATAFORSEO_* / ANTHROPIC_API_KEY are set.
uv run python -m seo_worker.cli optimize-estimate --page-ids 1,2   # cost gate
uv run python -m seo_worker.cli optimize --page-ids 1,2
uv run python -m seo_worker.cli apply-webflow --suggestion-id 1    # stage to Webflow (no publish)

# 6. Open the dashboard
make up                     # full stack, dashboard at http://localhost:5173
```

## Testing

```bash
make test         # pure-logic unit tests + ingestion contract tests (offline, deterministic)
make test-db      # integration + e2e tests (requires a live Postgres)
make smoke-claude # one real Anthropic batch over a few seeded pages (needs ANTHROPIC_API_KEY)
```

## Credentials needed for live data

| Source     | What to provide                                                          |
|------------|--------------------------------------------------------------------------|
| GSC        | Service-account JSON with access to the property; `GSC_PROPERTY`         |
| GA4        | Service-account JSON; `GA4_PROPERTY_ID`                                   |
| Webflow    | API token; `WEBFLOW_SITE_ID`; collection route templates + `WEBFLOW_FIELD_MAP` |
| Semrush    | API key (or use the MCP adapter for prototyping)                         |
| DataForSEO | `DATAFORSEO_LOGIN` + `DATAFORSEO_PASSWORD` (competitor / top-10 research) |
| Claude     | `ANTHROPIC_API_KEY`                                                       |

Until provided, ingestion + SERP research run against fixtures and the suggestion engine uses a
deterministic mock, so the full pipeline (detect → optimize → stage to Webflow) is exercisable
end-to-end offline. Webflow write-backs are always **staged, never published**.

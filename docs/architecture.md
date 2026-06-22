# Architecture

## Layers

```
packages/core/seo_core      framework-free domain library (no FastAPI/DB/network at import)
  config.py                 settings + all tunable flagging thresholds
  urls/normalize.py         cross-source URL canonicalization (the join keystone)
  db/{models,base,schema}   ORM (schema source of truth) + async engine + partition helpers
  ingestion/                records, client Protocols, adapters (real + fixture), idempotent upserts
  flagging/                 windows → rules → scoring → reconcile (+ loader, service)
  suggestions/              schema, cached rubric prompt, Batch/mock engines, generation
  content/fetch.py          live page parsing for suggestion context
  review.py                 review-queue read/write + audit transitions
  pipeline.py               orchestration used by worker and API

apps/worker                 APScheduler jobs + CLI + demo seed
apps/api                    FastAPI REST + Google OAuth
frontend                    React + Vite review dashboard
```

## Data model (Postgres)

- **`pages`** — canonical inventory, one row per live URL (`canonical_url` is the join key
  for GSC/Semrush; `path` for GA4). Idempotent on `webflow_item_id`.
- **`page_url_aliases`** — every observed raw URL → normalized form → resolved `page_id`
  (NULL = unmatched, surfaced rather than dropped).
- **`metric_daily`** — one wide per-(page, source, day) series; `PRIMARY KEY (page_id, source,
  metric_date)`; RANGE-partitioned monthly. The PK makes re-pulls idempotent.
- **`query_metric_daily`** — GSC per-(page, query, day) for ranking evidence; partitioned.
- **`flags`** — type/severity/score/status + frozen `evidence`. Partial unique index keeps at
  most one *active* flag per (page, type).
- **`suggestions`** — AI original kept separate from human `edited_*`; version + provenance
  (model/tokens/cost) + `custom_id` for batch mapping.
- **`review_events`** — append-only audit log. **`job_runs`** — run observability/watermarks.

## Flagging

A weekly pass (`flagging/service.py`) loads each active page, runs three detectors, scores the
candidates against site-relative stats, and reconciles idempotently:

- **Cadence** — 30/60/90/180 days since publish/last-update; largest milestone only; re-flag
  cooldown so a page reviewed at a given freshness isn't re-opened.
- **Traffic decay** — trailing 28d vs prior 28d GSC clicks (≤ −30%), with a min-clicks noise
  floor and YoY corroboration when ≥13 months of history exist.
- **Ranking decay** — key-query position slips (GSC) + Semrush position/keyword loss.
- **Priority score** ∈ [0,100] = `100·sigmoid(w_value·Value + w_decline·Decline + w_rank·RankRisk
  + w_cadence·CadenceBoost − bias)`. Surfaces *high historical value, now declining* first;
  YoY agreement boosts, unverified seasonality discounts. All weights/thresholds in `config.py`.

Reconciliation updates active flags in place (never resetting human status), opens new ones,
auto-resolves recovered ones, and re-opens expired snoozes — so repeated runs are no-ops on
unchanged data.

## Suggestions

Open flags above the score cutoff (one per page, top flag) are sent to Claude via the **Batch
API** with a **cached** SEO rubric system prompt and a **structured-output** schema. Results map
back by `custom_id`; rows record model/token/cost provenance, version, and supersede prior
versions. A `MockSuggestionEngine` runs offline and in tests.

## Review flow

FastAPI serves the queue (`GET /flags`), page detail (`GET /pages/{id}`), and actions
(dismiss/snooze/review flags; approve/edit/dismiss suggestions; regenerate). Every mutation
appends a `ReviewEvent` with the acting user. The React dashboard renders the queue sorted by
priority and a per-page review view with sparklines, evidence, the editable suggestion, and the
audit timeline.

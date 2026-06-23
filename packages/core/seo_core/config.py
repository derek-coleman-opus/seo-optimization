"""Central configuration: settings + every flagging threshold in one place.

Thresholds live here (not scattered through the rules) so they can be tuned against
the seeded scenario and a backtest without code changes. Values are overridable via
environment variables / ``.env``.
"""

from __future__ import annotations

import json
from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class FlaggingThresholds(BaseSettings):
    """Tunable knobs for the flagging engine. Prefixed ``FLAG_`` in the environment."""

    model_config = SettingsConfigDict(env_prefix="FLAG_", extra="ignore")

    # Trailing-window definition
    window_days: int = 28  # whole weeks → neutralizes day-of-week effects
    finalization_lag_days: int = 3  # GSC finalizes data ~2-3 days late; current window ends today-3

    # Traffic decay
    traffic_decay_pct: float = 0.30  # flag when trailing-28d clicks fall >= this fraction
    min_clicks: int = 50  # prior-window floor; suppresses low-traffic noise
    min_abs_drop: int = 20  # absolute click drop floor

    # Ranking decay
    rank_slip_positions: float = 3.0  # a key query "slipped" if avg position worsened by >= this
    rank_strong_slip_positions: float = 5.0  # single high-impression query slip that flags alone
    min_query_impressions: int = 100  # ignore low-impression queries
    max_prior_position: float = 20.0  # only care about queries that were on page 1-2
    min_slipping_queries: int = 2  # flag if >= this many key queries slipped
    top_n_queries: int = 10  # key queries per page, by trailing impressions

    # Cadence (days since publish / last-update)
    cadence_windows: tuple[int, ...] = (30, 60, 90, 180)
    cadence_cooldown_days: int = 90  # re-surface untouched stale pages this often

    # Scoring weights + intercept (see flagging/scoring.py)
    w_value: float = 1.4
    w_decline: float = 1.6
    w_rank: float = 1.0
    w_cadence: float = 0.3
    score_bias: float = 1.5  # intercept; spreads scores across [0, 100]

    @field_validator("cadence_windows", mode="before")
    @classmethod
    def _parse_windows(cls, v: object) -> object:
        if isinstance(v, str):
            return tuple(int(x) for x in v.split(",") if x.strip())
        return v


class Settings(BaseSettings):
    """Top-level application settings."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Database
    database_url: str = "postgresql+asyncpg://seo:seo@localhost:5432/seo"

    # Site under management
    seo_site_origin: str = "https://opus.pro"
    seo_parked_hosts: str = "www.opus.pro"

    # Google Search Console
    gsc_service_account_file: str | None = None
    gsc_property: str = "sc-domain:opus.pro"

    # GA4
    ga4_service_account_file: str | None = None
    ga4_property_id: str | None = None

    # Webflow
    webflow_api_token: str | None = None
    webflow_site_id: str | None = None
    webflow_collection_routes: dict[str, str] = Field(default_factory=dict)
    # CMS field slugs to write back into (per the site's collection schema).
    webflow_field_map: dict[str, str] = Field(
        default_factory=lambda: {"title": "name", "meta": "meta-description", "body": "post-body"}
    )

    # Semrush
    semrush_api_key: str | None = None
    semrush_database: str = "us"

    # DataForSEO (competitor / top-10 SERP research for the optimization step)
    dataforseo_login: str | None = None
    dataforseo_password: str | None = None
    dataforseo_location_code: int = 2840  # United States
    dataforseo_language_code: str = "en"
    serp_top_n: int = 10
    research_cache_days: int = 14  # reuse cached SERP research within this window (cost)
    # Rough per-call cost estimates (USD) for the pre-run cost gate.
    dataforseo_cost_per_serp: float = 0.002

    # Ingestion: directory of recorded fixtures used when credentials are absent.
    fixtures_dir: str = "fixtures"

    # Anthropic
    anthropic_api_key: str | None = None
    suggestion_model: str = "claude-opus-4-8"
    suggestion_score_cutoff: float = 55.0
    # Cost control for the (expensive) optimization step.
    optimize_max_queries_per_page: int = 3  # cap SERP calls per page
    optimize_est_input_tokens: int = 6000  # for the pre-run LLM cost estimate
    optimize_est_output_tokens: int = 1200

    # Auth
    google_oauth_client_id: str | None = None
    google_oauth_client_secret: str | None = None
    session_secret: str = "change-me-in-prod"
    auth_allowed_domain: str = "opus.pro"
    auth_admin_emails: str = ""

    thresholds: FlaggingThresholds = Field(default_factory=FlaggingThresholds)

    @field_validator("webflow_collection_routes", mode="before")
    @classmethod
    def _parse_routes(cls, v: object) -> object:
        if isinstance(v, str):
            return json.loads(v) if v.strip() else {}
        return v

    @field_validator("webflow_field_map", mode="before")
    @classmethod
    def _parse_field_map(cls, v: object) -> object:
        if isinstance(v, str):
            return json.loads(v) if v.strip() else {}
        return v

    @property
    def parked_hosts(self) -> set[str]:
        return {h.strip().lower() for h in self.seo_parked_hosts.split(",") if h.strip()}

    @property
    def admin_emails(self) -> set[str]:
        return {e.strip().lower() for e in self.auth_admin_emails.split(",") if e.strip()}

    @property
    def sync_database_url(self) -> str:
        """Alembic / sync-driver variant of the async URL."""
        return self.database_url.replace("+asyncpg", "").replace("postgresql://", "postgresql://")


@lru_cache
def get_settings() -> Settings:
    return Settings()

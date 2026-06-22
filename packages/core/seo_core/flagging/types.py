"""Plain data structures shared by the (pure) flagging rules and scoring.

Keeping these free of ORM/DB types is what lets ``rules`` and ``scoring`` be unit
tested with hand-built inputs and no database.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from seo_core.enums import FlagType, Severity


@dataclass
class QuerySeries:
    """A GSC query's per-day impressions and average position for one page."""

    query: str
    impressions: dict[date, float] = field(default_factory=dict)
    positions: dict[date, float] = field(default_factory=dict)


@dataclass
class PageInput:
    """Everything the rules need about one page — assembled from the DB by reconcile,
    or built by hand in tests."""

    page_id: int
    published_at: date | None = None
    last_updated_at: date | None = None
    # reference_date of the most recent *resolved* cadence flag (drives re-flag cooldown).
    last_reviewed_reference: date | None = None
    # when that most recent cadence flag was resolved (drives the cooldown timer).
    last_cadence_resolved_on: date | None = None
    gsc_clicks: dict[date, float] = field(default_factory=dict)
    ga4_sessions: dict[date, float] = field(default_factory=dict)
    semrush_position: dict[date, float] = field(default_factory=dict)
    semrush_keywords: dict[date, float] = field(default_factory=dict)
    queries: list[QuerySeries] = field(default_factory=list)
    history_start: date | None = None  # earliest metric date we hold (gates YoY)


@dataclass
class ScoringInputs:
    """The signals the composite priority score consumes."""

    clicks_prior: float = 0.0  # historical value proxy (prior-window clicks)
    decline_pct: float = 0.0  # 0..1, positive = traffic lost
    yoy_pct: float | None = None  # negative = down year-over-year
    seasonality_unverified: bool = False  # < ~13 months history → YoY unavailable
    weighted_position_slip: float = 0.0  # impression-weighted positions worsened (>= 0)
    days_since: int = 0  # days since publish/update (cadence)


@dataclass
class FlagCandidate:
    """A would-be flag emitted by a rule, before/after scoring."""

    flag_type: FlagType
    severity: Severity
    evidence: dict
    scoring: ScoringInputs
    score: float = 0.0


@dataclass(frozen=True)
class SiteStats:
    """Site-relative normalization constants, computed once per flagging pass."""

    p95_clicks: float

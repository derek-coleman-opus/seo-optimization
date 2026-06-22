"""Composite priority score.

Ranks **"high historical value, now declining"** pages highest. One score in
``[0, 100]`` per flag; the review queue sorts on it descending.

    score = 100 * sigmoid( w_value·Value + w_decline·Decline
                           + w_rank·RankRisk + w_cadence·CadenceBoost − bias )

    Value     = log1p(clicks_prior) / log1p(P95_clicks)   # log-scaled, site-relative
    Decline   = clamp(decline_pct, 0, 1) · agreement       # ×1.25 if YoY also down;
                                                          #   ×0.7 if seasonality unverified
    RankRisk  = clamp(weighted_position_slip / 10, 0, 1)
    CadenceBoost = clamp(days_since / 180, 0, 1)                    # mild tiebreaker

Value + Decline is the core: high value with no decline scores low (page is fine);
high decline with tiny value scores low (nobody cared). It takes *both* to surface.
The ``bias`` intercept spreads scores across the full range instead of compressing
them into the top half of the sigmoid.
"""

from __future__ import annotations

import math
from collections.abc import Iterable

from seo_core.config import FlaggingThresholds
from seo_core.flagging.types import ScoringInputs, SiteStats


def _sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


def _clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def _percentile(values: list[float], q: float) -> float:
    xs = sorted(v for v in values if v is not None)
    if not xs:
        return 0.0
    k = (len(xs) - 1) * q
    lo, hi = math.floor(k), math.ceil(k)
    if lo == hi:
        return float(xs[int(k)])
    return xs[lo] * (hi - k) + xs[hi] * (k - lo)


def compute_site_stats(clicks_prior_values: Iterable[float]) -> SiteStats:
    """Compute site-relative normalization constants once per pass."""
    values = [v for v in clicks_prior_values if v and v > 0]
    return SiteStats(p95_clicks=_percentile(values, 0.95))


def compute_score(s: ScoringInputs, site: SiteStats, t: FlaggingThresholds) -> float:
    raw_value = math.log1p(max(s.clicks_prior, 0.0)) / math.log1p(max(site.p95_clicks, 1.0))
    value = _clamp(raw_value, 0, 1)

    if s.yoy_pct is not None and s.yoy_pct < 0:
        agreement = 1.25  # genuine decline corroborated YoY
    elif s.seasonality_unverified:
        agreement = 0.7  # can't rule out a seasonal trough yet
    else:
        agreement = 1.0
    decline = _clamp(_clamp(s.decline_pct, 0, 1) * agreement, 0, 1)

    rank = _clamp(s.weighted_position_slip / 10.0, 0, 1)
    cadence = _clamp(s.days_since / 180.0, 0, 1)

    linear = t.w_value * value + t.w_decline * decline + t.w_rank * rank + t.w_cadence * cadence
    return round(100.0 * _sigmoid(linear - t.score_bias), 2)


def score_candidates(candidates: list, site: SiteStats, t: FlaggingThresholds) -> None:
    """Fill ``candidate.score`` in place for a page's candidates."""
    for c in candidates:
        c.score = compute_score(c.scoring, site, t)

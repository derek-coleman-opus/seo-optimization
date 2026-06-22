"""Scoring: pin the *relative* ordering the queue depends on."""

from seo_core.config import FlaggingThresholds
from seo_core.flagging.scoring import compute_score, compute_site_stats
from seo_core.flagging.types import ScoringInputs, SiteStats

T = FlaggingThresholds()
SITE = SiteStats(p95_clicks=1000.0)


def test_site_stats_p95():
    stats = compute_site_stats([0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100])
    assert 90 <= stats.p95_clicks <= 100


def test_ordering_high_value_decliner_first():
    high_value_decliner = ScoringInputs(
        clicks_prior=800, decline_pct=0.6, yoy_pct=-0.5, weighted_position_slip=5, days_since=30
    )
    stale_but_healthy = ScoringInputs(clicks_prior=800, decline_pct=0.0, days_since=180)
    low_value_decliner = ScoringInputs(
        clicks_prior=8, decline_pct=0.7, seasonality_unverified=True, days_since=30
    )
    fresh = ScoringInputs(clicks_prior=8, decline_pct=0.0, days_since=15)

    s = [compute_score(x, SITE, T) for x in (high_value_decliner, stale_but_healthy,
                                             low_value_decliner, fresh)]
    # high-value decliner > stale-but-healthy > low-value decliner > fresh
    assert s == sorted(s, reverse=True)
    assert len(set(s)) == 4  # all distinct
    assert all(0 <= v <= 100 for v in s)


def test_yoy_agreement_boosts_over_seasonality_unverified():
    base = {"clicks_prior": 500, "decline_pct": 0.5, "weighted_position_slip": 0, "days_since": 10}
    corroborated = compute_score(ScoringInputs(**base, yoy_pct=-0.4), SITE, T)
    unverified = compute_score(ScoringInputs(**base, seasonality_unverified=True), SITE, T)
    assert corroborated > unverified


def test_no_decline_high_value_is_not_top():
    healthy = compute_score(ScoringInputs(clicks_prior=900, decline_pct=0.0), SITE, T)
    declining = compute_score(
        ScoringInputs(clicks_prior=900, decline_pct=0.6, yoy_pct=-0.5), SITE, T
    )
    assert declining > healthy

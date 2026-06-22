"""Flagging rules: cadence, traffic decay, ranking decay.

Pure functions over :class:`PageInput`. Each detector returns a
:class:`FlagCandidate` (with the evidence snapshot and scoring inputs) or ``None``.
Reconciliation (idempotency, re-flag avoidance) lives in ``reconcile.py`` because it
needs flag history; these functions only answer "is this true right now?".
"""

from __future__ import annotations

from datetime import date

from seo_core.config import FlaggingThresholds
from seo_core.enums import FlagType, Severity
from seo_core.flagging import windows as W
from seo_core.flagging.types import FlagCandidate, PageInput, ScoringInputs

_CADENCE_TYPE = {
    30: FlagType.CADENCE_30,
    60: FlagType.CADENCE_60,
    90: FlagType.CADENCE_90,
    180: FlagType.CADENCE_180,
}


def _months_of_history(page: PageInput, as_of: date) -> float:
    if page.history_start is None:
        return 0.0
    return (as_of - page.history_start).days / 30.4


def _gsc_click_windows(page: PageInput, as_of: date, t: FlaggingThresholds):
    cur, prior = W.trailing_windows(as_of, t.window_days, t.finalization_lag_days)
    return (
        W.series_sum(page.gsc_clicks, cur),
        W.series_sum(page.gsc_clicks, prior),
        cur,
        prior,
    )


def detect_cadence(page: PageInput, as_of: date, t: FlaggingThresholds) -> FlagCandidate | None:
    reference = page.last_updated_at or page.published_at
    if reference is None:
        return None
    days_since = (as_of - reference).days
    crossed = [w for w in sorted(t.cadence_windows) if days_since >= w]
    if not crossed:
        return None
    milestone = crossed[-1]  # largest milestone crossed — not one flag per milestone
    flag_type = _CADENCE_TYPE.get(milestone, FlagType.CADENCE_180)
    severity = Severity.LOW if milestone < 90 else (
        Severity.MEDIUM if milestone < 180 else Severity.HIGH
    )
    _, clicks_prior, _, _ = _gsc_click_windows(page, as_of, t)
    evidence = {
        "basis": "last_updated_at" if page.last_updated_at else "published_at",
        "reference_date": reference.isoformat(),
        "days_since": days_since,
        "window": milestone,
    }
    return FlagCandidate(
        flag_type=flag_type,
        severity=severity,
        evidence=evidence,
        scoring=ScoringInputs(clicks_prior=clicks_prior, days_since=days_since),
    )


def detect_traffic_decay(
    page: PageInput, as_of: date, t: FlaggingThresholds
) -> FlagCandidate | None:
    cur_clicks, prior_clicks, cur_w, _prior_w = _gsc_click_windows(page, as_of, t)
    if prior_clicks < t.min_clicks:  # low-traffic noise floor
        return None
    abs_drop = prior_clicks - cur_clicks
    decline = W.pct_decline(cur_clicks, prior_clicks)
    if decline is None or decline < t.traffic_decay_pct or abs_drop < t.min_abs_drop:
        return None

    # Year-over-year corroboration when we have enough history.
    yoy_pct: float | None = None
    yoy_clicks: float | None = None
    seasonality_unverified = _months_of_history(page, as_of) < 13
    if not seasonality_unverified:
        yw = W.yoy_window(cur_w)
        if W.series_has_data(page.gsc_clicks, yw):
            yoy_clicks = W.series_sum(page.gsc_clicks, yw)
            d = W.pct_decline(cur_clicks, yoy_clicks)
            yoy_pct = -d if d is not None else None  # negative = down YoY
        else:
            seasonality_unverified = True

    ga4_cur = W.series_sum(page.ga4_sessions, cur_w)

    severity = (
        Severity.HIGH if decline >= 0.6 else Severity.MEDIUM if decline >= 0.45 else Severity.LOW
    )
    evidence = {
        "metric": "gsc_clicks",
        "current_28d": round(cur_clicks, 1),
        "prior_28d": round(prior_clicks, 1),
        "abs_drop": round(abs_drop, 1),
        "pct_change": round(-decline, 4),
        "yoy_28d": round(yoy_clicks, 1) if yoy_clicks is not None else None,
        "yoy_pct": round(yoy_pct, 4) if yoy_pct is not None else None,
        "ga4_sessions_28d": round(ga4_cur, 1),
        "seasonality_unverified": seasonality_unverified,
    }
    return FlagCandidate(
        flag_type=FlagType.TRAFFIC_DECAY,
        severity=severity,
        evidence=evidence,
        scoring=ScoringInputs(
            clicks_prior=prior_clicks,
            decline_pct=decline,
            yoy_pct=yoy_pct,
            seasonality_unverified=seasonality_unverified,
        ),
    )


def detect_ranking_decay(
    page: PageInput, as_of: date, t: FlaggingThresholds
) -> FlagCandidate | None:
    cur_w, prior_w = W.trailing_windows(as_of, t.window_days, t.finalization_lag_days)

    # Rank this page's queries by current-window impressions, keep the top N.
    ranked = []
    for q in page.queries:
        cur_impr = W.series_sum(q.impressions, cur_w)
        pos_now = W.weighted_position(q.positions, q.impressions, cur_w)
        pos_prior = W.weighted_position(q.positions, q.impressions, prior_w)
        if pos_now is None or pos_prior is None:
            continue
        ranked.append((q.query, cur_impr, pos_now, pos_prior))
    ranked.sort(key=lambda r: r[1], reverse=True)
    top = ranked[: t.top_n_queries]

    slipped: list[dict] = []
    for query, impr, pos_now, pos_prior in top:
        delta = pos_now - pos_prior  # positive = worse
        if (
            impr >= t.min_query_impressions
            and pos_prior <= t.max_prior_position
            and delta >= t.rank_slip_positions
        ):
            slipped.append(
                {
                    "query": query,
                    "pos_now": round(pos_now, 1),
                    "pos_prior": round(pos_prior, 1),
                    "delta": round(delta, 1),
                    "impressions_28d": round(impr, 1),
                }
            )

    # Semrush corroboration (sees positions even where GSC shows no clicks yet).
    sem_now = W.simple_avg(page.semrush_position, cur_w)
    sem_prior = W.simple_avg(page.semrush_position, prior_w)
    sem_delta = (sem_now - sem_prior) if (sem_now is not None and sem_prior is not None) else None
    kw_now = W.simple_avg(page.semrush_keywords, cur_w)
    kw_prior = W.simple_avg(page.semrush_keywords, prior_w)
    keywords_lost = max(0.0, (kw_prior or 0.0) - (kw_now or 0.0))

    strong = any(s["delta"] >= t.rank_strong_slip_positions for s in slipped)
    sem_fired = sem_delta is not None and sem_delta >= t.rank_slip_positions
    fired = len(slipped) >= t.min_slipping_queries or strong or sem_fired
    if not fired:
        return None

    if slipped:
        num = sum(s["delta"] * s["impressions_28d"] for s in slipped)
        den = sum(s["impressions_28d"] for s in slipped)
        weighted_slip = (num / den) if den > 0 else max(s["delta"] for s in slipped)
    else:
        weighted_slip = sem_delta or 0.0

    severity = (
        Severity.HIGH
        if (strong or len(slipped) >= 3)
        else Severity.MEDIUM if len(slipped) >= 2 else Severity.LOW
    )
    clicks_prior = W.series_sum(page.gsc_clicks, prior_w)
    evidence = {
        "queries": slipped,
        "semrush_pos_delta": round(sem_delta, 2) if sem_delta is not None else None,
        "keywords_lost": round(keywords_lost, 1),
    }
    return FlagCandidate(
        flag_type=FlagType.RANKING_DECAY,
        severity=severity,
        evidence=evidence,
        scoring=ScoringInputs(clicks_prior=clicks_prior, weighted_position_slip=weighted_slip),
    )


def evaluate_page(page: PageInput, as_of: date, t: FlaggingThresholds) -> list[FlagCandidate]:
    """Run all detectors for one page. Scores are filled later (needs site-wide stats)."""
    candidates = [
        detect_cadence(page, as_of, t),
        detect_traffic_decay(page, as_of, t),
        detect_ranking_decay(page, as_of, t),
    ]
    return [c for c in candidates if c is not None]

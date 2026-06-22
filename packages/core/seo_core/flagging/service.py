"""Orchestrates one flagging pass: load → score (site-relative) → reconcile."""

from __future__ import annotations

from datetime import date

from sqlalchemy.ext.asyncio import AsyncSession

from seo_core.config import get_settings
from seo_core.flagging import windows as W
from seo_core.flagging.loader import load_page_inputs
from seo_core.flagging.reconcile import reconcile_page
from seo_core.flagging.rules import evaluate_page
from seo_core.flagging.scoring import compute_site_stats, score_candidates


async def run_flagging(session: AsyncSession, as_of: date | None = None) -> dict:
    """Evaluate every active page, reconcile flags idempotently, return a summary."""
    t = get_settings().thresholds
    as_of = as_of or date.today()

    inputs = await load_page_inputs(session, as_of)
    if not inputs:
        return {"pages": 0, "candidates": {}, "p95_clicks": 0.0}

    # Site-relative normalization: P95 of prior-window clicks across ALL active pages.
    _, prior = W.trailing_windows(as_of, t.window_days, t.finalization_lag_days)
    site = compute_site_stats(W.series_sum(p.gsc_clicks, prior) for p in inputs)

    counts: dict[str, int] = {}
    for page in inputs:
        candidates = evaluate_page(page, as_of, t)
        score_candidates(candidates, site, t)
        await reconcile_page(session, page, candidates, as_of, t)
        for c in candidates:
            counts[c.flag_type.value] = counts.get(c.flag_type.value, 0) + 1

    return {"pages": len(inputs), "candidates": counts, "p95_clicks": round(site.p95_clicks, 1)}

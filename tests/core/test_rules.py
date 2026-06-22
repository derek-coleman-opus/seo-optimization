from datetime import date, timedelta

from seo_core.config import FlaggingThresholds
from seo_core.enums import FlagType, Severity
from seo_core.flagging import windows as W
from seo_core.flagging.rules import (
    detect_cadence,
    detect_ranking_decay,
    detect_traffic_decay,
    evaluate_page,
)
from seo_core.flagging.types import PageInput, QuerySeries

T = FlaggingThresholds()
AS_OF = date(2026, 6, 22)
CUR, PRIOR = W.trailing_windows(AS_OF, T.window_days, T.finalization_lag_days)


def fill(window: W.Window, value: float) -> dict[date, float]:
    out, cur = {}, window.start
    while cur <= window.end:
        out[cur] = value
        cur += timedelta(days=1)
    return out


# --- traffic decay ---

def test_traffic_decay_fires_on_real_drop():
    page = PageInput(
        page_id=1,
        gsc_clicks=fill(PRIOR, 20.0) | fill(CUR, 7.5),  # 560 -> 210, -62.5%
        history_start=date(2024, 1, 1),  # >13 months → YoY attempted
    )
    flag = detect_traffic_decay(page, AS_OF, T)
    assert flag is not None
    assert flag.flag_type is FlagType.TRAFFIC_DECAY
    assert flag.severity is Severity.HIGH
    assert flag.evidence["pct_change"] < -0.6
    assert flag.scoring.clicks_prior == 560.0


def test_traffic_decay_suppressed_below_min_clicks():
    page = PageInput(page_id=2, gsc_clicks=fill(PRIOR, 1.0) | fill(CUR, 0.2))  # 28 -> ~6
    assert detect_traffic_decay(page, AS_OF, T) is None


def test_traffic_decay_ignores_growth():
    page = PageInput(page_id=3, gsc_clicks=fill(PRIOR, 10.0) | fill(CUR, 15.0))
    assert detect_traffic_decay(page, AS_OF, T) is None


def test_seasonality_unverified_without_history():
    page = PageInput(
        page_id=4,
        gsc_clicks=fill(PRIOR, 20.0) | fill(CUR, 8.0),
        history_start=AS_OF - timedelta(days=120),  # < 13 months
    )
    flag = detect_traffic_decay(page, AS_OF, T)
    assert flag is not None
    assert flag.evidence["seasonality_unverified"] is True
    assert flag.scoring.yoy_pct is None


# --- cadence ---

def test_cadence_picks_largest_milestone_crossed():
    page = PageInput(page_id=5, last_updated_at=AS_OF - timedelta(days=95))
    flag = detect_cadence(page, AS_OF, T)
    assert flag is not None
    assert flag.flag_type is FlagType.CADENCE_90
    assert flag.severity is Severity.MEDIUM
    assert flag.evidence["basis"] == "last_updated_at"


def test_cadence_none_when_fresh():
    page = PageInput(page_id=6, published_at=AS_OF - timedelta(days=10))
    assert detect_cadence(page, AS_OF, T) is None


def test_cadence_180_is_high_severity():
    page = PageInput(page_id=7, published_at=AS_OF - timedelta(days=200))
    flag = detect_cadence(page, AS_OF, T)
    assert flag.flag_type is FlagType.CADENCE_180
    assert flag.severity is Severity.HIGH


# --- ranking decay ---

def test_ranking_decay_fires_on_strong_single_query_slip():
    q = QuerySeries(
        query="ai video editor",
        impressions=fill(PRIOR, 10.0) | fill(CUR, 10.0),  # 280 impr each window
        positions=fill(PRIOR, 6.0) | fill(CUR, 14.0),  # slipped 8 positions
    )
    page = PageInput(page_id=8, gsc_clicks=fill(PRIOR, 30.0) | fill(CUR, 25.0), queries=[q])
    flag = detect_ranking_decay(page, AS_OF, T)
    assert flag is not None
    assert flag.flag_type is FlagType.RANKING_DECAY
    assert flag.severity is Severity.HIGH  # delta >= strong-slip threshold
    assert flag.evidence["queries"][0]["query"] == "ai video editor"
    assert flag.scoring.weighted_position_slip >= 5


def test_ranking_decay_ignores_low_impression_queries():
    q = QuerySeries(
        query="obscure",
        impressions=fill(PRIOR, 1.0) | fill(CUR, 1.0),  # 28 impr < 100
        positions=fill(PRIOR, 5.0) | fill(CUR, 20.0),
    )
    page = PageInput(page_id=9, queries=[q])
    assert detect_ranking_decay(page, AS_OF, T) is None


def test_evaluate_page_can_emit_multiple_flags():
    page = PageInput(
        page_id=10,
        last_updated_at=AS_OF - timedelta(days=200),
        gsc_clicks=fill(PRIOR, 20.0) | fill(CUR, 6.0),
    )
    types = {c.flag_type for c in evaluate_page(page, AS_OF, T)}
    assert FlagType.CADENCE_180 in types
    assert FlagType.TRAFFIC_DECAY in types

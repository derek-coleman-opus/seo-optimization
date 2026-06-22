from datetime import date, timedelta

from seo_core.flagging import windows as W


def fill(window: W.Window, value: float) -> dict[date, float]:
    out, cur = {}, window.start
    while cur <= window.end:
        out[cur] = value
        cur += timedelta(days=1)
    return out


def test_trailing_windows_bounds():
    as_of = date(2026, 6, 22)
    cur, prior = W.trailing_windows(as_of, window_days=28, lag_days=3)
    assert cur.end == date(2026, 6, 19)  # as_of - 3 (finalization lag)
    assert (cur.end - cur.start).days == 27  # 28 inclusive days
    assert prior.end == cur.start - timedelta(days=1)
    assert (prior.end - prior.start).days == 27
    assert cur.start == prior.end + timedelta(days=1)  # adjacent, no gap/overlap


def test_series_sum_respects_window():
    cur, prior = W.trailing_windows(date(2026, 6, 22), 28, 3)
    series = fill(cur, 10.0) | fill(prior, 5.0)
    assert W.series_sum(series, cur) == 280.0
    assert W.series_sum(series, prior) == 140.0


def test_pct_decline():
    assert W.pct_decline(70, 100) == 0.3
    assert W.pct_decline(120, 100) == -0.2  # growth → negative decline
    assert W.pct_decline(5, 0) is None


def test_yoy_window_is_364_days_back():
    cur, _ = W.trailing_windows(date(2026, 6, 22), 28, 3)
    yw = W.yoy_window(cur)
    assert yw.start == cur.start - timedelta(days=364)
    assert (cur.start.weekday()) == (yw.start.weekday())  # weekday aligned


def test_weighted_position_prefers_high_impression_days():
    w = W.Window(date(2026, 6, 1), date(2026, 6, 2))
    positions = {date(2026, 6, 1): 2.0, date(2026, 6, 2): 10.0}
    impressions = {date(2026, 6, 1): 90.0, date(2026, 6, 2): 10.0}
    # weighted toward the low-position high-impression day
    assert W.weighted_position(positions, impressions, w) == (2 * 90 + 10 * 10) / 100

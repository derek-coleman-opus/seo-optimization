"""Trailing-window aggregation — pure functions over ``{date: value}`` series.

The window length defaults to 28 days (whole weeks → neutralizes day-of-week
effects) and the "current" window ends ``as_of - lag_days`` because GSC finalizes
data ~2-3 days late.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta

Series = Mapping[date, float | None]


@dataclass(frozen=True)
class Window:
    start: date
    end: date  # inclusive

    def contains(self, d: date) -> bool:
        return self.start <= d <= self.end


def trailing_windows(as_of: date, window_days: int, lag_days: int) -> tuple[Window, Window]:
    """Return (current, prior) adjacent trailing windows ending at ``as_of - lag_days``."""
    end = as_of - timedelta(days=lag_days)
    current = Window(end - timedelta(days=window_days - 1), end)
    prior = Window(current.start - timedelta(days=window_days), current.start - timedelta(days=1))
    return current, prior


def yoy_window(current: Window, years: int = 1) -> Window:
    """Same-length window one year earlier, shifted by a multiple of 7 to keep weekday
    alignment (364 days/yr)."""
    shift = timedelta(days=364 * years)
    return Window(current.start - shift, current.end - shift)


def series_sum(series: Series, w: Window) -> float:
    return float(sum(v for d, v in series.items() if v is not None and w.contains(d)))


def series_has_data(series: Series, w: Window) -> bool:
    return any(v is not None and w.contains(d) for d, v in series.items())


def simple_avg(series: Series, w: Window) -> float | None:
    vals = [v for d, v in series.items() if v is not None and w.contains(d)]
    return sum(vals) / len(vals) if vals else None


def weighted_position(positions: Series, impressions: Series, w: Window) -> float | None:
    """Impression-weighted average position over the window (falls back to a simple mean
    when no impression weights are present)."""
    num = den = 0.0
    for d, pos in positions.items():
        if pos is None or not w.contains(d):
            continue
        wt = impressions.get(d) or 0.0
        num += pos * wt
        den += wt
    if den > 0:
        return num / den
    return simple_avg(positions, w)


def pct_decline(current: float, prior: float) -> float | None:
    """Fraction lost: positive means decline. ``None`` if there's no prior baseline."""
    if prior <= 0:
        return None
    return (prior - current) / prior

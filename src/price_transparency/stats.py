"""Small statistics helpers (stdlib only)."""

from __future__ import annotations

import math
from collections.abc import Sequence


def percentile(values: Sequence[float], q: float) -> float | None:
    """Linear-interpolated percentile (q in 0..100); None for no data."""
    if not 0 <= q <= 100:
        raise ValueError(f"percentile must be between 0 and 100, got {q}")
    if not values:
        return None
    xs = sorted(values)
    pos = (len(xs) - 1) * q / 100
    lo = math.floor(pos)
    hi = min(lo + 1, len(xs) - 1)
    return float(xs[lo] + (xs[hi] - xs[lo]) * (pos - lo))


def median(values: Sequence[float]) -> float | None:
    return percentile(values, 50)


def mad(values: Sequence[float]) -> float | None:
    """Median absolute deviation from the median."""
    m = median(values)
    if m is None:
        return None
    return median([abs(v - m) for v in values])


def robust_z(x: float, center: float, spread: float) -> float | None:
    """0.6745 * (x - center) / spread, or None when the spread is zero."""
    if spread <= 0:
        return None
    return 0.6745 * (x - center) / spread


MIN_LOG_SPREAD = 0.1  # floor on the log-scale MAD so a tight cluster does not make 5% look odd


def log_robust_z(values: Sequence[float]) -> list[float | None]:
    """Robust z-score of each positive value on the log scale, within the list.

    The spread is the median absolute deviation, floored at MIN_LOG_SPREAD.
    """
    logs = [math.log(v) for v in values]
    m, d = median(logs), mad(logs)
    if m is None or d is None:
        return [None] * len(values)
    return [robust_z(x, m, max(d, MIN_LOG_SPREAD)) for x in logs]

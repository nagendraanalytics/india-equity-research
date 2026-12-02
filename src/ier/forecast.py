"""How far a share's price has typically moved over the next few trading days, from its own history.

Not a prediction of direction and not a price target. It assumes no drift: the range is centred on today's
close and sized by the past year's daily moves (68% range = one standard deviation, 95% = two).
Real prices have fat tails, so moves outside the range happen more often than the percentages suggest.
Pure functions, no database.
"""
from __future__ import annotations

import math

HORIZONS = (5, 10, 20)
LOOKBACK = 252
MIN_BARS = 60
LABEL = "typical-range estimate from past price moves, not a prediction or a price target"


def _daily_sigma(closes: list[float]) -> float | None:
    w = closes[-(LOOKBACK + 1):]
    rets = [math.log(w[i] / w[i - 1]) for i in range(1, len(w)) if w[i - 1] > 0 and w[i] > 0]
    if len(rets) < MIN_BARS - 1:
        return None
    m = sum(rets) / len(rets)
    return math.sqrt(sum((r - m) ** 2 for r in rets) / (len(rets) - 1))


def forecast(closes: list[float]) -> dict:
    out: dict = {"status": "no_data", "close": None, "daily_move_pct": None, "ranges": [], "lines": [], "label": LABEL}
    if not closes:
        return out
    last = closes[-1]
    out["close"] = round(last, 2)
    sigma = _daily_sigma(closes) if len(closes) >= MIN_BARS else None
    if sigma is None or sigma == 0:
        out["status"] = "short_history"
        return out
    out["status"] = "ok"
    out["daily_move_pct"] = round(sigma * 100, 2)
    for d in HORIZONS:
        s = sigma * math.sqrt(d)
        out["ranges"].append({"days": d, "low_68": round(last * math.exp(-s), 2), "high_68": round(last * math.exp(s), 2),
                              "low_95": round(last * math.exp(-2 * s), 2), "high_95": round(last * math.exp(2 * s), 2)})
    r = out["ranges"][1]
    out["lines"] = [f"Over the next 10 trading days the price has typically stayed between {r['low_68']:,.2f} and {r['high_68']:,.2f} "
                    f"(about two times in three), and between {r['low_95']:,.2f} and {r['high_95']:,.2f} (about 19 times in 20)."]
    return out


def cone(closes: list[float], days: int = 20) -> list[dict]:
    """The same ranges as `forecast`, one row per day, for drawing the widening fan. Empty without enough history."""
    sigma = _daily_sigma(closes) if len(closes) >= MIN_BARS else None
    if not sigma:
        return []
    last = closes[-1]
    rows = []
    for d in range(1, days + 1):
        s = sigma * math.sqrt(d)
        rows.append({"day": d, "low_68": round(last * math.exp(-s), 2), "high_68": round(last * math.exp(s), 2),
                     "low_95": round(last * math.exp(-2 * s), 2), "high_95": round(last * math.exp(2 * s), 2)})
    return rows

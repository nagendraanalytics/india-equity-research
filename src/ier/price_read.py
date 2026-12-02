"""A plain-words read of a share's price history. Pure functions, no database.

Trend against the 50- and 200-day averages, returns over 1/3/6/12 months, where the price sits in its
52-week range, the fall from the 52-week high, how bumpy the daily moves have been, and today's volume
against the last 20 sessions. A description of what has happened, not a forecast or an instruction.
"""
from __future__ import annotations

import math

from ier.algos.core import Bar

YEAR = 252
HORIZONS = {"1m": 21, "3m": 63, "6m": 126, "1y": 252}
MIN_BARS = 21
FULL = 200


def _ret(closes: list[float], n: int) -> float | None:
    if len(closes) <= n or closes[-n - 1] == 0:
        return None
    return round((closes[-1] / closes[-n - 1] - 1) * 100, 2)


def _sma(closes: list[float], n: int) -> float | None:
    return sum(closes[-n:]) / n if len(closes) >= n else None


def _trend(closes: list[float]) -> dict | None:
    s50, s200, last = _sma(closes, 50), _sma(closes, 200), closes[-1]
    if s50 is None or s200 is None:
        return None
    if last > s50 and last > s200:
        return {"state": "up", "text": "The price is above its 50-day and 200-day averages: the recent direction is up (a description, not a forecast)."}
    if last < s50 and last < s200:
        return {"state": "down", "text": "The price is below its 50-day and 200-day averages: the recent direction is down (a description, not a forecast)."}
    return {"state": "mixed", "text": "The price is between its 50-day and 200-day averages, so the trend is mixed."}


def _range(closes: list[float]) -> dict | None:
    w = closes[-YEAR:]
    lo, hi = min(w), max(w)
    if hi == lo:
        return None
    pos = round((closes[-1] - lo) / (hi - lo) * 100, 1)
    where = ("at its 52-week high" if pos >= 99.95 else "at its 52-week low" if pos <= 0.05
             else f"{pos:.0f}% of the way up its 52-week range")
    return {"low": round(lo, 2), "high": round(hi, 2), "position_pct": pos, "text": f"The price is {where} ({lo:,.2f} to {hi:,.2f})."}


def _vol(closes: list[float]) -> dict | None:
    w = closes[-(YEAR + 1):]
    rets = [w[i] / w[i - 1] - 1 for i in range(1, len(w)) if w[i - 1] > 0]
    if len(rets) < 20:
        return None
    m = sum(rets) / len(rets)
    ann = round(math.sqrt(sum((r - m) ** 2 for r in rets) / (len(rets) - 1)) * math.sqrt(YEAR) * 100, 1)
    word = "calm" if ann < 20 else "moderately bumpy" if ann < 35 else "very bumpy"
    return {"annualised_pct": ann, "text": f"Daily moves have been {word} (about {ann:.0f}% a year)."}


def _volume(bars: list[Bar]) -> dict | None:
    v = [b.volume for b in bars[-20:]]
    if len(v) < 20 or not all(x is not None for x in v) or sum(v) == 0:
        return None
    ratio = round(v[-1] / (sum(v) / 20), 2)
    how = "busier than" if ratio >= 1.5 else "quieter than" if ratio <= 0.67 else "in line with"
    return {"ratio": ratio, "text": f"Today's volume is {how} the last 20 sessions' average."}


def price_read(bars: list[Bar]) -> dict:
    out: dict = {"as_of": None, "close": None, "status": "no_data", "trend": None, "returns": {k: None for k in HORIZONS},
                 "range": None, "drawdown_pct": None, "volatility": None, "volume": None, "lines": [], "note": "needs daily prices"}
    if not bars:
        return out
    closes = [b.close for b in bars]
    out.update(as_of=bars[-1].day.isoformat(), close=round(closes[-1], 2))
    out["returns"] = {k: _ret(closes, n) for k, n in HORIZONS.items()}
    lines: list[str] = []
    if len(bars) < MIN_BARS:
        out.update(status="short_history", note=f"Only {len(bars)} daily prices so far; need {MIN_BARS} for a read.")
        return out
    out["trend"] = _trend(closes)
    out["range"] = _range(closes)
    out["volatility"] = _vol(closes)
    out["volume"] = _volume(bars)
    peak = max(closes[-YEAR:])
    out["drawdown_pct"] = round((closes[-1] / peak - 1) * 100, 2) if peak else None
    if out["trend"]:
        lines.append(out["trend"]["text"])
    moves = [f"{lab} {out['returns'][k]:+.1f}%" for k, lab in (("1m", "1 month"), ("3m", "3 months"), ("6m", "6 months"), ("1y", "1 year"))
             if out["returns"][k] is not None]
    if moves:
        lines.append("Change over " + ", ".join(moves) + ".")
    if out["range"]:
        lines.append(out["range"]["text"])
    if out["drawdown_pct"] is not None and out["drawdown_pct"] < -0.05:
        lines.append(f"It is {abs(out['drawdown_pct']):.1f}% below its 52-week high.")
    for k in ("volatility", "volume"):
        if out[k]:
            lines.append(out[k]["text"])
    out["lines"] = lines
    if len(bars) >= FULL:
        out["status"], out["note"] = "ok", ""
    else:
        out["status"], out["note"] = "short_history", f"Only {len(bars)} daily prices; need {FULL} for the 200-day average and a full trend read."
    return out


NEAR_HIGH_PCT = 5.0   # within this share of the 52-week high counts as "near" it


def near_high(read: dict, pct: float = NEAR_HIGH_PCT) -> bool:
    """True when the price is within `pct` percent of its 52-week high (from a price_read result)."""
    d = read.get("drawdown_pct")
    return d is not None and d >= -pct

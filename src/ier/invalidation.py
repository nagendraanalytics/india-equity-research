"""'What would make me wrong': where each view would stop holding. Pure functions, no database.

Short term: reference levels worked out from the daily closes (50- and 200-day averages and the
lowest close of the last 20 and 60 sessions). The review level is the nearest one below today's
close; a close under it is the sign to look again. Long term: the strengths in the rules that are
adding to the score, with the benchmark each one would have to cross to stop helping, plus the
red-flag thresholds not yet reached. These are prompts for a person's own review, not instructions.
"""
from __future__ import annotations

from ier.algos.core import Bar

_LEVELS = (("sma50", "50-day average", 50), ("sma200", "200-day average", 200),
           ("low20", "lowest close of the last 20 sessions", 20), ("low60", "lowest close of the last 60 sessions", 60))
MIN_BARS = 20
_OPS = {"gt": (lambda v, t: v > t, "above"), "gte": (lambda v, t: v >= t, "at or above"),
        "lt": (lambda v, t: v < t, "below"), "lte": (lambda v, t: v <= t, "at or below")}


def _level_value(closes: list[float], level_id: str, n: int) -> float | None:
    if len(closes) < n:
        return None
    window = closes[-n:]
    return sum(window) / n if level_id.startswith("sma") else min(window)


def _fmt(x: float) -> str:
    return f"{x:,.2f}"


def price_levels(bars: list[Bar]) -> dict:
    """Reference levels, the review level and a plain sentence about them."""
    if len(bars) < MIN_BARS:
        return {"as_of": bars[-1].day.isoformat() if bars else None, "close": bars[-1].close if bars else None,
                "levels": [], "review_level": None, "status": "no_data",
                "note": "Not enough price history yet to set a review level."}
    closes = [b.close for b in bars]
    close = closes[-1]
    levels = []
    for level_id, label, n in _LEVELS:
        v = _level_value(closes, level_id, n)
        if v is not None:
            levels.append({"id": level_id, "label": label, "value": round(v, 2),
                           "distance_pct": round((v / close - 1.0) * 100.0, 1)})
    below = [x for x in levels if x["value"] < close]
    base = {"as_of": bars[-1].day.isoformat(), "close": round(close, 2), "levels": levels}
    if below:
        review = max(below, key=lambda x: x["value"])
        return {**base, "review_level": review, "status": "above",
                "note": (f"The short-term view weakens if the price closes below the {review['label']} "
                         f"({_fmt(review['value'])}), {abs(review['distance_pct']):.1f}% under the last close.")}
    nearest = min(levels, key=lambda x: x["value"])
    return {**base, "review_level": None, "status": "below_all",
            "note": (f"The price is already below all of its reference levels, so the short-term view is already weak. "
                     f"A close back above the {nearest['label']} ({_fmt(nearest['value'])}) would be the first sign of repair.")}


def long_term_watch(details: list[dict], limit: int = 5) -> list[dict]:
    """Long-term strengths and the benchmark each would have to cross to stop adding to the score."""
    out = []
    for d in details:
        if d.get("horizon") != "long" or not d.get("effect", 0) > 0:
            continue
        higher = d["comparison"] == "higher_better"
        out.append({"metric": d["metric"], "sub_score": d["sub_score"], "value": d["value"],
                    "benchmark": d["benchmark"], "effect": round(d["effect"], 2),
                    "turns_when": "falls below" if higher else "rises above",
                    "gap": round(abs(d["value"] - d["benchmark"]), 4)})
    out.sort(key=lambda x: x["effect"], reverse=True)
    return out[:limit]


def red_flag_watch(flags: list[dict], values: dict[str, float]) -> list[dict]:
    """Every red-flag rule with its threshold, the current value (if known) and whether it has triggered."""
    out = []
    for f in flags:
        test, word = _OPS[f["operator"]]
        value = values.get(f["metric"])
        out.append({"metric": f["metric"], "rule": f"{word} {f['threshold']:g}", "threshold": f["threshold"],
                    "value": value, "triggered": bool(value is not None and test(value, f["threshold"]))})
    return out

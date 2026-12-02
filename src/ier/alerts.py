"""Plain-words alerts about a company's price and flags, from the stored price read. Pure functions.

These describe what the data shows now. They are not forecasts and never say when to trade.
"""
from __future__ import annotations

from ier.plan import RAN_UP_PCT
from ier.price_read import near_high


def price_alerts(name: str, rating: str | None, read: dict, red_flags: list | None = None) -> list[str]:
    out: list[str] = []
    ret = (read.get("returns") or {}).get("1y")
    if read and near_high(read) and ret is not None and ret >= RAN_UP_PCT:
        out.append(f"{name}: up {round(ret)}% in a year and near its 52-week high. If you add, consider doing it in parts.")
    if rating == "accumulate" and (read.get("trend") or {}).get("state") == "down":
        out.append(f"{name}: the company scores well but its recent price trend is weak. You may want to wait for it to steady.")
    if red_flags:
        out.append(f"{name}: a red flag is showing ({red_flags[0]}).")
    return out

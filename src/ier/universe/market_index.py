"""Equal-weighted market index built from the companies' stored price files.

Each day's return is the plain average of the day's returns of every company that has a bar on
that day and an earlier bar (moves of more than 40% in a day are skipped as probable splits). The index starts at 100 on the first bar date and is chained from
there. It is a research view of the loaded companies, not a published index.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date

from ier.algos.core import Bar

# Closes are not adjusted for splits or bonuses, so a one-day move beyond this is treated as a corporate
# action and left out of that day's average (PLACEHOLDER limit; Indian price bands are at most 20%).
MAX_DAILY_MOVE = 0.4


def equal_weight_index(companies: list[list[Bar]], days: int | None = None) -> list[tuple[date, float]]:
    returns: dict[date, list[float]] = defaultdict(list)
    first: date | None = None
    for bars in companies:
        for prev, cur in zip(bars, bars[1:]):
            r = cur.close / prev.close - 1 if prev.close > 0 else None
            if r is not None and abs(r) <= MAX_DAILY_MOVE:
                returns[cur.day].append(r)
        if bars:
            first = bars[0].day if first is None else min(first, bars[0].day)
    if not returns or first is None:
        return []
    level = 100.0
    out = [(first, level)]
    for day in sorted(returns):
        level *= 1 + sum(returns[day]) / len(returns[day])
        out.append((day, level))
    if days is not None and len(out) > days:
        out = out[-days:]
        base = out[0][1]
        out = [(d, v / base * 100) for d, v in out]
    return out

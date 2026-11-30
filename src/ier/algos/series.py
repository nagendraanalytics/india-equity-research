"""Loading price bars (company files) and index bars (series_points)."""
from __future__ import annotations

import math
from datetime import date
from typing import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from ier.algos.core import Bar
from ier.db.models import SeriesPoint
from ier.agents.technicals import parse_prices
from ier.tools.feeds import PRICES, list_feed_files
from ier.tools.local_filings import FetchRefused


def clean_bars(rows: Iterable[tuple[date, float, float | None]]) -> list[Bar]:
    out: dict[date, Bar] = {}
    for d, c, v in rows:
        if c is None or not math.isfinite(c) or c <= 0:
            continue
        if v is not None and (not math.isfinite(v) or v < 0):
            v = None
        out[d] = Bar(d, float(c), v)
    return [out[d] for d in sorted(out)]


SPLIT_RATIOS = (2.0, 3.0, 4.0, 5.0, 10.0)   # 1:1 bonus or 1:2 split = 2, 2:1 bonus = 3, 1:5 split = 5, 1:10 split = 10
SPLIT_TOLERANCE = 0.20                       # the day's own price move on top of the split (circuit limit is 20%)


def _split_ratio(prev_close: float, close: float) -> float | None:
    """The nominal split ratio if a fall from prev_close to close is a bonus/split, else None."""
    r = prev_close / close
    if r < SPLIT_RATIOS[0] * (1 - SPLIT_TOLERANCE):
        return None
    best = min(SPLIT_RATIOS, key=lambda n: abs(math.log(r / n)))
    return best if abs(r / best - 1) <= SPLIT_TOLERANCE else None


def adjust_for_splits(bars: list[Bar]) -> list[Bar]:
    """Make older prices comparable after a bonus issue or stock split.

    Raw exchange closes drop by the ratio on the ex-date (a 1:1 bonus halves the price), which looks
    like a crash and breaks every trend score. A one-day fall of about 2x, 3x, 4x, 5x or 10x is read
    as that ratio; every earlier close is divided by it (volume multiplied). Falls under about 1.6x
    are never touched, so real moves are kept. Splits stack. Price rises (reverse splits) are not
    adjusted. Odd ratios (for example a 1:2 bonus = 1.5x) are not detected.
    """
    if len(bars) < 2:
        return list(bars)
    out: list[Bar] = [bars[-1]]
    factor = 1.0
    for i in range(len(bars) - 1, 0, -1):
        ratio = _split_ratio(bars[i - 1].close, bars[i].close)
        if ratio:
            factor *= ratio
        b = bars[i - 1]
        out.append(Bar(b.day, b.close / factor, None if b.volume is None else b.volume * factor) if factor != 1.0 else b)
    return out[::-1]


def load_price_bars(isin: str, local_dir: str | None) -> tuple[list[Bar], int | None]:
    """(bars oldest first, number of price files) or ([], None) when there is nothing to read."""
    if not local_dir:
        return [], None
    try:
        paths = list_feed_files(isin, local_dir, PRICES)
    except FetchRefused:
        return [], None
    if not paths:
        return [], None
    rows: list[tuple[date, float, float | None]] = []
    for p in paths:
        rows.extend(parse_prices(p.read_text(encoding="utf-8", errors="replace")))
    return adjust_for_splits(clean_bars(rows)), len(paths)


def load_index_bars(session: Session, series_id: str) -> list[Bar]:
    pts = session.execute(
        select(SeriesPoint.day, SeriesPoint.value).where(SeriesPoint.series_id == series_id).order_by(SeriesPoint.day)
    ).all()
    return clean_bars((d, v, None) for d, v in pts)

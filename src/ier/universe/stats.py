"""Real listing dates and average daily traded value for the universe filter.

``build_universe`` drops any company whose listing date or average daily value is unknown, so these
two numbers decide whether a company is analysed at all. Listing dates come from NSE's
``EQUITY_L.csv`` (columns ``ISIN NUMBER`` and ``DATE OF LISTING``, headers may carry leading
spaces). The daily value is the mean of close x volume over the last ``sessions`` rows of the
company's stored ``prices__nse__*.csv``; a company without a price file or volume is left unknown.
"""
from __future__ import annotations

import csv
import httpx
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ier.agents.technicals import parse_prices
from ier.db.models import Instrument


@dataclass
class StatsLoad:
    updated: int
    unknown: int


def _parse_date(text: str):
    for fmt in ("%d-%b-%Y", "%d-%m-%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text.strip().title(), fmt).date()
        except ValueError:
            continue
    return None


def load_listing_dates(path: Path, session: Session) -> StatsLoad:
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        names = {(n or "").strip().lower(): n for n in (reader.fieldnames or [])}
        isin_c = names.get("isin number") or names.get("isin")
        date_c = names.get("date of listing")
        if isin_c is None or date_c is None:
            raise ValueError(f"{path}: needs ISIN NUMBER and DATE OF LISTING columns; found {list(names)}")
        found = {}
        for row in reader:
            d = _parse_date(row.get(date_c) or "")
            isin = (row.get(isin_c) or "").strip().upper()
            if isin and d:
                found[isin] = d
    updated = 0
    for inst in session.scalars(select(Instrument).where(Instrument.isin.in_(list(found)))):
        inst.listing_date = found[inst.isin]
        updated += 1
    session.flush()
    return StatsLoad(updated=updated, unknown=len(found) - updated)


def compute_avg_daily_value(session: Session, local_dir: str, sessions: int = 20) -> int:
    root = Path(local_dir).expanduser()
    count = 0
    for inst in session.scalars(select(Instrument)):
        files = sorted((root / inst.isin).glob("prices__nse__*.csv"))
        if not files:
            continue
        rows = [(c, v) for _, c, v in parse_prices(files[-1].read_text(encoding="utf-8")) if v]
        rows = rows[-sessions:]
        if not rows:
            continue
        inst.avg_daily_value = sum(c * v for c, v in rows) / len(rows)
        count += 1
    session.flush()
    return count


LISTING_URL = "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv"


def fetch_listing_file(dest: Path, *, client: httpx.Client | None = None) -> Path:
    """Download NSE's EQUITY_L.csv (archive host only, no redirects). ValueError if refused."""
    own = client is None
    client = client or httpx.Client(headers={"User-Agent": "india-equity-research/1.0 (personal research; read-only)"},
                                    timeout=30, follow_redirects=False)
    try:
        resp = client.get(LISTING_URL)
    except httpx.HTTPError as exc:
        raise ValueError(f"EQUITY_L.csv request failed: {exc}") from exc
    finally:
        if own:
            client.close()
    if resp.status_code != 200:
        raise ValueError(f"EQUITY_L.csv: HTTP {resp.status_code}")
    if resp.text.lstrip().lower().startswith(("<!doctype", "<html")):
        raise ValueError("EQUITY_L.csv: got a web page instead of the list")
    Path(dest).write_text(resp.text, encoding="utf-8")
    return Path(dest)

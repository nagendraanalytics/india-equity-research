"""Promoter pledging from BSE's shareholding-pattern filings.

Every listed company files a quarterly shareholding pattern with BSE as an XBRL file. The promoter
group's own block (context ShareholdingOfPromoterAndPromoterGroup_ContextI) states how many shares
the promoters hold and how many are pledged. We store pledged / held * 100 as the metric
`promoter_pledging` (percent of the promoter holding that is pledged), dated by the filing date.

Checked on the Hetzner server on 2026-12-01 for TCS (flag false) and Aster DM (314,068,872 of
468,832,391 promoter shares pledged = 66.99%, which equals BSE's own 0.6699 fraction).
Only share pledges count; non-disposal undertakings and other encumbrances are not included.
NOT verified: BSE's terms of use for programmatic access and redistribution (docs/PLACEHOLDERS.md).
"""
from __future__ import annotations

import calendar
import re
from datetime import date, datetime

from sqlalchemy import select

from ier.db.models import Fact, Instrument, Source
from ier.tools.bse_filings import SHP_FILE_URL, BseBlocked, BseClient, BseError

METRIC = "promoter_pledging"
TIER = 1                                  # an exchange filing
PROMOTER_CONTEXT = "ShareholdingOfPromoterAndPromoterGroup_ContextI"
_FLAG = re.compile(r"<in-bse-shp:WhetherAnySharesHeldByPromotersAreEncumberedUnderPledged\s+"
                   r'contextRef="MainI"[^>]*>\s*(true|false)\b', re.I)


def _promoter_number(xml: str, tag: str) -> float | None:
    m = re.search(rf'<in-bse-shp:{tag}\s+contextRef="{PROMOTER_CONTEXT}"[^>]*>\s*([\d.]+)\s*<', xml)
    return float(m.group(1)) if m else None


def parse_pledging(xml: str) -> float | None:
    """Percent of the promoter group's shares that are pledged; 0.0 when BSE says none are;
    None when the file does not say (never a guess)."""
    held = _promoter_number(xml, "NumberOfShares")
    pledged = _promoter_number(xml, "NumberOfSharesEncumberedUnderPledged")
    if held and held > 0 and pledged is not None:
        return round(pledged / held * 100.0, 2)
    flag = _FLAG.search(xml)
    if flag and flag.group(1).lower() == "false":
        return 0.0
    return None


def _quarter_end(label: str) -> date | None:
    """'September 2026' -> 2026-09-30."""
    m = re.fullmatch(r"\s*([A-Za-z]+)\s+(\d{4})\s*", label or "")
    months = {n.lower(): i for i, n in enumerate(calendar.month_name) if n}
    if not m or m.group(1).lower() not in months:
        return None
    month, year = months[m.group(1).lower()], int(m.group(2))
    return date(year, month, calendar.monthrange(year, month)[1])


def _filed(row: dict) -> date | None:
    try:
        return datetime.fromisoformat(str(row.get("filing_date_time"))[:19]).date()
    except ValueError:
        return None


def update_pledging(session, client: BseClient, *, now: datetime, symbols: list[str] | None = None) -> dict:
    """Store the latest quarter's promoter pledging for every company with a BSE code.
    Safe to repeat: the same figure for the same quarter is not stored twice."""
    q = select(Instrument).where(Instrument.bse_code.is_not(None)).order_by(Instrument.nse_code)
    wanted = [s.strip().upper() for s in (symbols or []) if s.strip()]
    if wanted:
        q = q.where(Instrument.nse_code.in_(wanted))
    companies = facts = 0
    errors: list[str] = []
    for inst in session.scalars(q).all():
        companies += 1
        label = inst.nse_code or inst.name
        try:
            quarters = client.shareholding_quarters(inst.bse_code)
            latest = quarters[0] if quarters else None
            if latest is None:
                errors.append(f"{label}: BSE lists no shareholding filing")
                continue
            period_end = _quarter_end(str(latest.get("qtr")))
            xml = client.shareholding_xml(str(latest.get("XbrlFile") or ""))
        except BseBlocked as exc:
            errors.append(f"{label}: {exc}")
            break
        except BseError as exc:
            errors.append(f"{label}: {exc}")
            continue
        value = parse_pledging(xml)
        if value is None or period_end is None:
            errors.append(f"{label}: could not read the promoter pledge from the {latest.get('qtr')} filing")
            continue
        url = SHP_FILE_URL.format(name=latest["XbrlFile"])
        src = session.scalars(select(Source).where(Source.url == url)).first()
        if src is None:
            src = Source(url=url, type="shareholding", tier=TIER)
            session.add(src)
        src.tier, src.status, src.fetch_date, src.publish_date = TIER, "ok", now, _filed(latest)
        session.flush()
        period = period_end.isoformat()
        exists = session.scalars(select(Fact.id).where(
            Fact.instrument_id == inst.id, Fact.metric == METRIC, Fact.period == period,
            Fact.value == value).limit(1)).first()
        if exists is None:
            session.add(Fact(instrument_id=inst.id, source_id=src.id, metric=METRIC, value=value,
                             unit="percent", period=period, period_end=period_end,
                             available_from=_filed(latest)))
            facts += 1
    return {"companies": companies, "facts": facts, "errors": errors}

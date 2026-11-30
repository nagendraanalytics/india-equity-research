"""Company financials, ratios and shareholding from the Tapetide REST API (https://api.tapetide.com/v1).

Each figure is stored as a Fact with the date it became public (available_from), so the research agents
and the report only use what was known at the time. Quarterly results come from the company's own
exchange filings as compiled by Tapetide, so the Source is Tier 2 (a compiler of Tier 1 filings).

LICENCE: the Pro+ plan allows programmatic access for personal, non-commercial research only. Showing this
data to customers needs a commercial (Enterprise) licence; confirm in writing before selling.

Read-only. The only host ever requested is api.tapetide.com, redirects are refused, the token is read from
the environment (IER_TAPETIDE_TOKEN) and never printed or stored. Only 200 responses count toward the
daily quota, and every call here is one counted call.
"""
from __future__ import annotations

import calendar
import hashlib
import json
import os
import time
from datetime import date, datetime, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ier.db.models import Fact, Instrument, Source

HOST = "api.tapetide.com"
BASE = "https://" + HOST + "/v1"
TIER = 2
MONTHS = {m: i for i, m in enumerate(calendar.month_abbr) if m}

# Tapetide row name -> (our metric, unit)
QUARTERLY_ROWS = {
    "Sales": ("revenue", "inr_crore"),
    "Operating Profit": ("operating_profit", "inr_crore"),
    "OPM %": ("operating_margin", "percent"),
    "Net Profit": ("net_profit", "inr_crore"),
    "EPS in Rs": ("eps", "inr"),
    "YoY Sales growth": ("revenue_growth", "percent"),
    "Profit before tax": ("profit_before_tax", "inr_crore"),
    "Interest": ("interest", "inr_crore"),
    "Tax %": ("tax_rate", "percent"),
}
RATIO_ROWS = {"ROCE %": ("roce", "percent")}
HOLDING_ROWS = {"Promoters": "promoter_holding", "FIIs": "fii_holding", "DIIs": "dii_holding"}


class TapetideError(Exception):
    pass


class TapetideClient:
    def __init__(self, token: str | None = None, *, transport=None, min_gap: float = 1.1,
                 sleep=time.sleep, timeout: float = 30.0):
        token = token if token is not None else os.environ.get("IER_TAPETIDE_TOKEN", "")
        if not token:
            raise TapetideError("no Tapetide token: set IER_TAPETIDE_TOKEN")
        self._http = httpx.Client(transport=transport, timeout=timeout, follow_redirects=False,
                                  headers={"Authorization": f"Bearer {token}", "Accept": "application/json",
                                           "User-Agent": "india-equity-research/1.0 (personal research; read-only)"})
        self._gap, self._sleep, self._last = min_gap, sleep, 0.0

    def get(self, path: str, **params) -> dict:
        for attempt in (1, 2):
            wait = self._gap - (time.monotonic() - self._last)
            if wait > 0:
                self._sleep(wait)
            self._last = time.monotonic()
            try:
                resp = self._http.get(BASE + path, params=params)
            except httpx.HTTPError as exc:
                raise TapetideError(f"could not reach Tapetide: {type(exc).__name__}") from None
            if resp.status_code == 429 and attempt == 1:
                self._sleep(max(1.0, float(resp.headers.get("retry-after", 5) or 5)))
                continue
            break
        if resp.status_code in (401, 403):
            raise TapetideError(f"Tapetide rejected the token (HTTP {resp.status_code}); check the plan and the token")
        if resp.status_code != 200:
            msg = ""
            try:
                msg = resp.json().get("error", {}).get("message", "")
            except Exception:  # noqa: BLE001
                pass
            raise TapetideError(f"Tapetide HTTP {resp.status_code}{': ' + msg if msg else ''}")
        try:
            return resp.json()
        except ValueError:
            raise TapetideError("Tapetide sent something that is not JSON") from None


def period_end(label: str) -> date | None:
    """'Sep 2026' -> 2026-09-30."""
    try:
        mon, year = label.split()
        m, y = MONTHS[mon[:3].title()], int(year)
        return date(y, m, calendar.monthrange(y, m)[1])
    except (ValueError, KeyError):
        return None


def _day(s) -> date | None:
    try:
        return date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


def _num(v) -> float | None:
    if isinstance(v, bool) or v is None:
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _section_facts(section: dict, rows: dict) -> list[dict]:
    avail = {a.get("period"): _day(a.get("available_from")) for a in section.get("availability") or []}
    out = []
    for row, (metric, unit) in rows.items():
        for label, raw in (section.get("data", {}).get(row) or {}).items():
            value, end = _num(raw), period_end(label)
            if value is None or end is None:
                continue
            out.append({"metric": metric, "value": value, "unit": unit, "period_end": end,
                        "available_from": avail.get(label)})
    return out


def quarterly_facts(section: dict) -> list[dict]:
    return _section_facts(section, QUARTERLY_ROWS)


def ratio_facts(section: dict) -> list[dict]:
    return _section_facts(section, RATIO_ROWS)


def shareholding_facts(body: dict) -> list[dict]:
    out = []
    for sec in body.get("data") or []:
        avail = sec.get("available_from") or {}
        for row, metric in HOLDING_ROWS.items():
            for label, raw in (sec.get("data", {}).get(row) or {}).items():
                value, end = _num(raw), period_end(label)
                if value is not None and end is not None:
                    out.append({"metric": metric, "value": value, "unit": "percent", "period_end": end,
                                "available_from": _day(avail.get(label))})
    pledge = body.get("promoter_pledge") or {}
    value, end = _num(pledge.get("pct_of_promoter_holding")), _day(pledge.get("as_of_date"))
    if value is not None and end is not None:
        out.append({"metric": "promoter_pledging", "value": value, "unit": "percent", "period_end": end,
                    "available_from": None})
    return out


def _sections(body: dict) -> list[dict]:
    data = body.get("data")
    return [d for d in data if isinstance(d, dict)] if isinstance(data, list) else []


def _store(session: Session, instrument: Instrument, url: str, facts: list[dict], now: datetime, raw: dict) -> int:
    src = session.scalars(select(Source).where(Source.url == url)).first()
    if src is None:
        src = Source(url=url, type="financials", tier=TIER)
        session.add(src)
    src.tier, src.status, src.fetch_date = TIER, "ok", now
    src.content_hash = hashlib.sha256(json.dumps(raw, sort_keys=True).encode()).hexdigest()
    dates = [f["available_from"] for f in facts if f["available_from"]]
    src.publish_date = max(dates) if dates else src.publish_date
    session.flush()
    saved = 0
    for f in facts:
        period = f"{f['period_end'].isoformat()}"
        exists = session.scalars(select(Fact.id).where(
            Fact.instrument_id == instrument.id, Fact.metric == f["metric"], Fact.period == period,
            Fact.value == f["value"]).limit(1)).first()
        if exists:
            continue
        session.add(Fact(instrument_id=instrument.id, source_id=src.id, metric=f["metric"], value=f["value"],
                         unit=f["unit"], period=period, period_end=f["period_end"], available_from=f["available_from"]))
        saved += 1
    session.flush()
    return saved


def update_company(session: Session, client: TapetideClient, instrument: Instrument, *, now: datetime | None = None) -> dict:
    """Fetch quarterly results, annual ratios and shareholding for one company and store them as Facts."""
    now = now or datetime.now(timezone.utc)
    sym = instrument.nse_code
    base = {"symbol": sym, "isin": instrument.isin}
    if not sym:
        return {**base, "status": "skipped", "saved": 0, "error": "no NSE code"}
    saved = 0
    try:
        for section, extract in (("quarterly", quarterly_facts), ("ratios", ratio_facts)):
            body = client.get(f"/stocks/{sym}/financials", section=section)
            facts = [f for sec in _sections(body) for f in extract(sec)]
            saved += _store(session, instrument, f"{BASE}/stocks/{sym}/financials?section={section}", facts, now, body)
        body = client.get(f"/stocks/{sym}/shareholding")
        saved += _store(session, instrument, f"{BASE}/stocks/{sym}/shareholding", shareholding_facts(body), now, body)
    except TapetideError as exc:
        return {**base, "status": "error", "saved": saved, "error": str(exc)}
    return {**base, "status": "ok", "saved": saved, "error": None}


def update_all(session: Session, client: TapetideClient, *, symbols: list[str] | None = None,
               now: datetime | None = None) -> list[dict]:
    q = select(Instrument).where(Instrument.nse_code.is_not(None)).order_by(Instrument.nse_code)
    if symbols:
        q = q.where(Instrument.nse_code.in_([s.strip().upper() for s in symbols]))
    results = []
    for inst in session.scalars(q).all():
        r = update_company(session, client, inst, now=now)
        results.append(r)
        if r["status"] == "error" and "rejected the token" in (r["error"] or ""):
            break      # every further call would fail the same way
    return results

"""Corporate actions from BSE's public announcements list: mergers, demergers, acquisitions, open offers,
delistings and stake sales, recorded as corporate events for the company page.

Uses the same client and access as the results downloader (bse_filings). Only records events; it never
changes a company's listing status, because a headline is not proof that a company has merged or closed.
Keyword rules below are PLACEHOLDERS and uncalibrated: they will miss some headlines and flag some wrong ones."""
from __future__ import annotations

from datetime import datetime, timedelta

from ier.corporate import add_event
from ier.tools.bse_filings import FILE_URL, NAME_OK, BseBlocked, BseClient, BseError, _published

# Takeover-code disclosures (insiders and promoters buying shares) are routine, not corporate actions.
_IGNORE = ("regulation 29", "reg. 29", "reg 29", "regulation 31", "sast", "newspaper", "trading window")
# First match wins; "demerger" must come before "merger".
_RULES = (
    ("open_offer", ("open offer",)),
    ("delisting", ("delist",)),
    ("demerger", ("demerger",)),
    ("merger", ("amalgamation", "merger")),
    ("scheme", ("scheme of arrangement",)),
    ("acquisition", ("acquisition", "acquire")),
    ("stake_sale", ("sale of stake", "stake sale", "divestment", "disposal of")),
)


def _text(row: dict) -> str:
    return f"{row.get('SUBCATNAME') or ''} {row.get('NEWSSUB') or row.get('HEADLINE') or ''}".lower()


def classify(row: dict) -> str | None:
    """The kind of corporate action an announcement row describes, or None for routine filings."""
    text = _text(row)
    if any(w in text for w in _IGNORE):
        return None
    for kind, words in _RULES:
        if any(w in text for w in words):
            return kind
    return None


def event_status(headline: str) -> str:
    t = (headline or "").lower()
    if "withdraw" in t:
        return "withdrawn"
    if any(w in t for w in ("completion", "completed", "consummat")):
        return "completed"
    return "pending"


def update_events(session, client: BseClient, *, now: datetime, days: int = 30, symbols: list[str] | None = None) -> dict:
    """Record corporate-action announcements of the last `days` days for every company with a BSE code."""
    from sqlalchemy import select

    from ier.db.models import Instrument
    q = select(Instrument).where(Instrument.bse_code.is_not(None)).order_by(Instrument.nse_code)
    wanted = [s.strip().upper() for s in (symbols or []) if s.strip()]
    if wanted:
        q = q.where(Instrument.nse_code.in_(wanted))
    companies = events = 0
    errors: list[str] = []
    end = now.date()
    for inst in session.scalars(q).all():
        companies += 1
        try:
            rows = client.list_announcements(inst.bse_code, end - timedelta(days=days), end)
        except BseBlocked as exc:
            errors.append(f"{inst.nse_code}: {exc}")
            break
        except BseError as exc:
            errors.append(f"{inst.nse_code}: {exc}")
            continue
        for r in rows:
            kind = classify(r)
            if kind is None:
                continue
            title = str(r.get("NEWSSUB") or r.get("HEADLINE") or "").strip()[:300]
            name = str(r.get("ATTACHMENTNAME") or "").strip()
            add_event(session, inst.isin, kind=kind, title=title, status=event_status(title),
                      event_date=_published(r), source_url=FILE_URL.format(name=name) if NAME_OK.fullmatch(name) else None)
            events += 1
    return {"companies": companies, "events": events, "errors": errors}

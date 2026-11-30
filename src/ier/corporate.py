"""Corporate links (foreign parents, subsidiaries) and events (mergers, offers, delistings).

Plain records entered from a CSV or from announcement feeds. Nothing here scores anything; the
company page shows them and the confidence rules can read them."""
from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ier.db.models import CorporateEvent, CorporateLink, Instrument

STATUSES = ("active", "merged", "delisted", "suspended")
EVENT_KINDS = ("merger", "demerger", "acquisition", "open_offer", "delisting", "stake_sale", "scheme", "other")
EVENT_STATUSES = ("pending", "completed", "withdrawn")
RELATIONS = ("parent", "subsidiary", "associate")


def _instrument(session: Session, isin: str) -> Instrument:
    inst = session.scalar(select(Instrument).where(Instrument.isin == isin))
    if inst is None:
        raise ValueError(f"unknown ISIN {isin!r}")
    return inst


def set_status(session: Session, isin: str, status: str, note: str | None = None) -> Instrument:
    if status not in STATUSES:
        raise ValueError(f"status must be one of {STATUSES}, got {status!r}")
    inst = _instrument(session, isin)
    inst.status = status
    if note:
        add_event(session, isin, kind="delisting" if status == "delisted" else "merger" if status == "merged" else "other",
                  title=note, status="completed", event_date=date.today())
    session.flush()
    return inst


def add_event(session: Session, isin: str, *, kind: str, title: str, status: str = "pending",
              event_date: date | None = None, source_url: str | None = None) -> CorporateEvent:
    if kind not in EVENT_KINDS:
        raise ValueError(f"kind must be one of {EVENT_KINDS}, got {kind!r}")
    if status not in EVENT_STATUSES:
        raise ValueError(f"status must be one of {EVENT_STATUSES}, got {status!r}")
    inst = _instrument(session, isin)
    found = session.scalar(select(CorporateEvent).where(
        CorporateEvent.instrument_id == inst.id, CorporateEvent.kind == kind,
        CorporateEvent.title == title, CorporateEvent.event_date == event_date))
    if found is not None:
        found.status = status
        session.flush()
        return found
    ev = CorporateEvent(instrument_id=inst.id, kind=kind, status=status, title=title,
                        event_date=event_date, source_url=source_url)
    session.add(ev)
    session.flush()
    return ev


def load_links_csv(session: Session, path: str | Path) -> dict:
    """Columns: nse_code, relation, related_name, ownership_pct, note, source_url (last three may be blank)."""
    added = unknown = 0
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            inst = session.scalar(select(Instrument).where(Instrument.nse_code == (row.get("nse_code") or "").strip()))
            if inst is None:
                unknown += 1
                continue
            rel = (row.get("relation") or "").strip()
            if rel not in RELATIONS:
                raise ValueError(f"relation must be one of {RELATIONS}, got {rel!r}")
            name = (row.get("related_name") or "").strip()
            exists = session.scalar(select(CorporateLink.id).where(
                CorporateLink.instrument_id == inst.id, CorporateLink.relation == rel,
                CorporateLink.related_name == name))
            if exists:
                continue
            pct = (row.get("ownership_pct") or "").strip()
            session.add(CorporateLink(instrument_id=inst.id, relation=rel, related_name=name,
                                      ownership_pct=float(pct) if pct else None,
                                      note=(row.get("note") or "").strip() or None,
                                      source_url=(row.get("source_url") or "").strip() or None))
            added += 1
    session.flush()
    return {"added": added, "unknown_company": unknown}

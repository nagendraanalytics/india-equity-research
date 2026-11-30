from datetime import date, datetime, timezone

import httpx
import pytest
from sqlalchemy import select

from ier.db.models import CorporateEvent, Instrument
from ier.tools import bse_announcements as ba
from ier.tools import bse_filings as bf

NOW = datetime(2026, 11, 30, 8, 0, tzinfo=timezone.utc)


def row(head, sub="Company Update", cat="Company Update", att="a1.pdf", dt="2026-11-27T10:00:00.000"):
    return {"SCRIP_CD": 500696, "NEWSSUB": head, "HEADLINE": head, "CATEGORYNAME": cat, "SUBCATNAME": sub,
            "DT_TM": dt, "NEWS_DT": dt, "ATTACHMENTNAME": att}


@pytest.mark.parametrize("r,kind", [
    (row("Scheme of amalgamation of ABC Ltd with XYZ Ltd", sub="Amalgamation / Merger"), "merger"),
    (row("Board approves scheme of arrangement"), "scheme"),
    (row("Demerger of consumer business into a new company"), "demerger"),
    (row("Open Offer to acquire up to 26% of the equity share capital"), "open_offer"),
    (row("Intimation of delisting of equity shares from BSE"), "delisting"),
    (row("Acquisition of 100% stake in ABC Private Limited", sub="Acquisition"), "acquisition"),
    (row("Sale of stake in subsidiary to a strategic buyer"), "stake_sale"),
])
def test_classify_recognises_corporate_actions(r, kind):
    assert ba.classify(r) == kind


@pytest.mark.parametrize("r", [
    row("Disclosure under Regulation 29(1) of SEBI (SAST) Regulations, 2011 - acquisition of shares"),
    row("Intimation of Board Meeting", sub="Board Meeting", cat="Board Meeting"),
    row("Financial Results for the quarter ended September 30, 2026", sub="Financial Results", cat="Result"),
    row("Newspaper publication of notice"),
])
def test_classify_ignores_routine_filings_and_takeover_disclosures(r):
    assert ba.classify(r) is None


def test_status_is_completed_only_when_the_headline_says_so():
    assert ba.event_status("Completion of acquisition of ABC") == "completed"
    assert ba.event_status("Board approves acquisition of ABC") == "pending"
    assert ba.event_status("Withdrawal of open offer") == "withdrawn"


def _client(rows):
    def handler(req: httpx.Request) -> httpx.Response:
        assert req.url.params["strCat"] == "-1"
        return httpx.Response(200, json={"Table": rows})
    return bf.BseClient(transport=httpx.MockTransport(handler), min_gap=0, sleep=lambda s: None)


def test_update_events_records_events_once_and_never_changes_listing_status(session):
    inst = Instrument(isin="INE0AAA00001", nse_code="AAA", bse_code="500696", name="AAA Ltd")
    session.add(inst)
    session.flush()
    rows = [row("Scheme of amalgamation of AAA Ltd with BBB Ltd", sub="Amalgamation / Merger"),
            row("Intimation of Board Meeting", sub="Board Meeting", cat="Board Meeting")]
    res = ba.update_events(session, _client(rows), now=NOW, days=30)
    assert res == {"companies": 1, "events": 1, "errors": []}
    ev = session.scalar(select(CorporateEvent))
    assert (ev.kind, ev.status, ev.event_date) == ("merger", "pending", date(2026, 11, 27))
    assert ev.source_url == "https://www.bseindia.com/xml-data/corpfiling/AttachLive/a1.pdf"
    assert ba.update_events(session, _client(rows), now=NOW, days=30)["events"] == 1   # same event, not duplicated
    assert session.query(CorporateEvent).count() == 1
    assert session.get(Instrument, inst.id).status == "active"                       # a person confirms closures

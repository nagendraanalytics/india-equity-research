from datetime import date

import pytest

from ier.corporate import add_event, load_links_csv, set_status
from ier.db.models import CorporateEvent, CorporateLink, Instrument
from tests.db.conftest import engine, session  # noqa: F401


def inst(session, isin, nse):
    i = Instrument(isin=isin, nse_code=nse, name=f"{nse} Ltd")
    session.add(i)
    session.flush()
    return i


def test_links_load_by_nse_code_skip_unknown_ones_and_do_not_duplicate(session, tmp_path):
    hul = inst(session, "INE030A01027", "HINDUNILVR")
    f = tmp_path / "links.csv"
    f.write_text("nse_code,relation,related_name,ownership_pct,note,source_url\n"
                 "HINDUNILVR,parent,Unilever PLC,61.9,Promoter group,https://example.test/sh\n"
                 "NOSUCH,parent,Somebody,10,,\n")
    assert load_links_csv(session, f) == {"added": 1, "unknown_company": 1}
    assert load_links_csv(session, f) == {"added": 0, "unknown_company": 1}
    link = session.query(CorporateLink).one()
    assert (link.instrument_id, link.relation, link.related_name, link.ownership_pct) == (hul.id, "parent", "Unilever PLC", 61.9)


def test_events_are_idempotent_and_status_change_is_recorded(session):
    i = inst(session, "INE000000001", "AAA")
    ev = add_event(session, i.isin, kind="merger", title="Scheme of amalgamation with BBB", status="pending",
                   event_date=date(2026, 12, 1), source_url="https://example.test/a")
    again = add_event(session, i.isin, kind="merger", title="Scheme of amalgamation with BBB", status="pending",
                      event_date=date(2026, 12, 1))
    assert ev.id == again.id and session.query(CorporateEvent).count() == 1
    set_status(session, i.isin, "merged", note="Merged into BBB")
    assert session.get(Instrument, i.id).status == "merged"
    with pytest.raises(ValueError):
        set_status(session, i.isin, "bogus")
    with pytest.raises(ValueError):
        add_event(session, "INE0000NOPE0", kind="merger", title="x")

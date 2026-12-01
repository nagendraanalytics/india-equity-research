from datetime import date, datetime, timezone

import httpx
import pytest
from sqlalchemy import select

from ier.db.models import Fact, Instrument, Source
from ier.tools import bse_filings as bf
from ier.tools import bse_shareholding as sh

NOW = datetime(2026, 12, 1, 8, 0, tzinfo=timezone.utc)
PROMOTER = "ShareholdingOfPromoterAndPromoterGroup_ContextI"


def xbrl(flag="true", shares=468832391, pledged=314068872, context=PROMOTER):
    """A trimmed BSE shareholding-pattern XBRL file, same tag names as the real Aster DM filing."""
    parts = [f'<in-bse-shp:WhetherAnySharesHeldByPromotersAreEncumberedUnderPledged contextRef="MainI">{flag}'
             '</in-bse-shp:WhetherAnySharesHeldByPromotersAreEncumberedUnderPledged>']
    # another category (foreign holders) carries its own, different pledged number: must be ignored
    parts.append('<in-bse-shp:NumberOfSharesEncumberedUnderPledged contextRef="Foreign_ContextI" '
                 'unitRef="shares" decimals="INF">1</in-bse-shp:NumberOfSharesEncumberedUnderPledged>')
    parts.append('<in-bse-shp:NumberOfShares contextRef="Foreign_ContextI" unitRef="shares" '
                 'decimals="INF">2</in-bse-shp:NumberOfShares>')
    if shares is not None:
        parts.append(f'<in-bse-shp:NumberOfShares contextRef="{context}" unitRef="shares" '
                     f'decimals="INF">{shares}</in-bse-shp:NumberOfShares>')
    if pledged is not None:
        parts.append(f'<in-bse-shp:NumberOfSharesEncumberedUnderPledged contextRef="{context}" '
                     f'unitRef="shares" decimals="INF">{pledged}</in-bse-shp:NumberOfSharesEncumberedUnderPledged>')
    return "<xbrli:xbrl>" + "\n".join(parts) + "</xbrli:xbrl>"


def test_pledged_percent_is_pledged_shares_over_promoter_shares():
    assert sh.parse_pledging(xbrl()) == pytest.approx(66.99, abs=0.01)   # 314068872 / 468832391


def test_flag_false_means_nothing_pledged():
    assert sh.parse_pledging(xbrl(flag="false", shares=None, pledged=None)) == 0.0


def test_only_the_promoter_group_block_counts():
    # the Foreign block says 1 of 2 shares pledged (50%); the promoter block says 0 of 100
    assert sh.parse_pledging(xbrl(shares=100, pledged=0)) == 0.0


def test_unreadable_filings_give_none_not_zero():
    assert sh.parse_pledging("<xbrli:xbrl></xbrli:xbrl>") is None
    assert sh.parse_pledging(xbrl(flag="true", shares=None, pledged=None)) is None
    assert sh.parse_pledging(xbrl(shares=0, pledged=5)) is None


QUARTERS = [{"qtrid": 131.0, "qtr": "September 2026", "XbrlFile": "500001_19102026_SHP.xml",
             "filing_date_time": "2026-10-19T18:33:16.72"},
            {"qtrid": 130.0, "qtr": "June 2026", "XbrlFile": "500001_old_SHP.xml",
             "filing_date_time": "2026-07-18T10:00:00"}]


def _client(xml, quarters=QUARTERS):
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path.endswith("SHPQNewFormat/w"):
            return httpx.Response(200, json={"Table": quarters})
        assert req.url.path.endswith("/500001_19102026_SHP.xml")      # only the newest quarter is fetched
        return httpx.Response(200, text=xml)
    return bf.BseClient(transport=httpx.MockTransport(handler), min_gap=0, sleep=lambda s: None)


def _inst(session):
    inst = Instrument(isin="INE0AAA00001", nse_code="AAA", bse_code="500001", name="AAA Ltd")
    session.add(inst)
    session.flush()
    return inst


def test_update_stores_one_dated_fact_with_a_tier_one_source(session):
    inst = _inst(session)
    res = sh.update_pledging(session, _client(xbrl()), now=NOW)
    assert res == {"companies": 1, "facts": 1, "errors": []}
    f = session.scalar(select(Fact).where(Fact.instrument_id == inst.id))
    assert f.metric == "promoter_pledging" and f.unit == "percent"
    assert f.value == pytest.approx(66.99, abs=0.01)
    assert (f.period, f.period_end, f.available_from) == ("2026-09-30", date(2026, 9, 30), date(2026, 10, 19))
    src = session.get(Source, f.source_id)
    assert src.tier == 1 and src.url.endswith("/500001_19102026_SHP.xml")


def test_repeat_run_does_not_duplicate_and_zero_is_stored(session):
    inst = _inst(session)
    sh.update_pledging(session, _client(xbrl(flag="false", shares=None, pledged=None)), now=NOW)
    again = sh.update_pledging(session, _client(xbrl(flag="false", shares=None, pledged=None)), now=NOW)
    assert again["facts"] == 0
    assert [f.value for f in session.scalars(select(Fact).where(Fact.instrument_id == inst.id))] == [0.0]


def test_unreadable_filing_stores_nothing_and_is_reported(session):
    _inst(session)
    res = sh.update_pledging(session, _client("<xbrli:xbrl></xbrli:xbrl>"), now=NOW)
    assert res["facts"] == 0 and len(res["errors"]) == 1 and "AAA" in res["errors"][0]
    assert session.query(Fact).count() == 0

from datetime import date, datetime, timezone

import httpx
import pytest
from sqlalchemy import select

from ier.db.models import Fact, Instrument, Source
from ier.tools import tapetide as tp
from ier.tools.tapetide import TapetideClient, TapetideError

QUARTERLY = {"data": [{
    "section": "quarterly", "period_type": "quarterly",
    "periods": ["Jun 2026", "Sep 2026"],
    "data": {
        "Sales": {"Jun 2026": 72275, "Sep 2026": 73188},
        "Operating Profit": {"Jun 2026": 18556, "Sep 2026": 18815},
        "OPM %": {"Jun 2026": 26, "Sep 2026": 26},
        "Net Profit": {"Jun 2026": 13420, "Sep 2026": 13934},
        "EPS in Rs": {"Jun 2026": 36.9, "Sep 2026": 38.37},
        "YoY Sales growth": {"Jun 2026": 14, "Sep 2026": 11},
        "Exceptional Items": {"Jun 2026": -668},
        "Tax %": {"Jun 2026": 25, "Sep 2026": None},
    },
    "availability": [{"period": "Jun 2026", "available_from": "2026-07-10"},
                     {"period": "Sep 2026", "available_from": "2026-10-09"}],
}], "meta": {}}
RATIOS = {"data": [{"section": "ratios", "periods": ["Mar 2026"], "data": {"ROCE %": {"Mar 2026": 63}},
                    "availability": [{"period": "Mar 2026", "available_from": "2026-04-10"}]}], "meta": {}}
HOLDING = {"data": [{"periods": ["Sep 2026"], "data": {"Promoters": {"Sep 2026": 71.77}, "FIIs": {"Sep 2026": 9.01}},
                     "available_from": {"Sep 2026": "2026-10-19"}}],
           "promoter_pledge": {"pct_of_promoter_holding": 0, "as_of_date": "2026-09-30"}, "meta": {}}


def mock(log=None, status=200, bodies=None):
    bodies = bodies or {"financials": QUARTERLY, "shareholding": HOLDING}

    def handler(req: httpx.Request) -> httpx.Response:
        if log is not None:
            log.append((req.url.host, req.url.path, dict(req.url.params), req.headers.get("authorization")))
        if status != 200:
            return httpx.Response(status, json={"error": {"code": "x", "message": "nope"}})
        key = req.url.path.rsplit("/", 1)[1]
        body = dict(bodies[key])
        if key == "financials" and req.url.params.get("section") == "ratios":
            body = RATIOS
        return httpx.Response(200, json=body)
    return TapetideClient("tpt_rt_secret", transport=httpx.MockTransport(handler), min_gap=0, sleep=lambda s: None)


def test_period_label_becomes_quarter_end_date():
    assert tp.period_end("Sep 2026") == date(2026, 9, 30)
    assert tp.period_end("Mar 2026") == date(2026, 3, 31)
    assert tp.period_end("garbage") is None


def test_quarterly_rows_become_named_facts_with_filing_dates_and_skip_missing_cells():
    facts = tp.quarterly_facts(QUARTERLY["data"][0])
    got = {(f["metric"], f["period_end"]): f for f in facts}
    f = got[("revenue", date(2026, 9, 30))]
    assert f["value"] == 73188 and f["available_from"] == date(2026, 10, 9) and f["unit"] == "inr_crore"
    assert got[("operating_margin", date(2026, 9, 30))]["unit"] == "percent"
    assert got[("revenue_growth", date(2026, 6, 30))]["value"] == 14
    assert got[("eps", date(2026, 9, 30))]["value"] == 38.37
    assert not any(m == "exceptional_items" for m, _ in got)       # unmapped rows are ignored
    assert ("tax_rate", date(2026, 9, 30)) not in got               # null cell is skipped, never zero


def test_ratio_and_shareholding_facts():
    assert tp.ratio_facts(RATIOS["data"][0])[0]["metric"] == "roce"
    hold = {f["metric"]: f for f in tp.shareholding_facts(HOLDING)}
    assert hold["promoter_holding"]["value"] == 71.77 and hold["promoter_holding"]["available_from"] == date(2026, 10, 19)
    assert hold["promoter_pledging"]["value"] == 0 and hold["promoter_pledging"]["period_end"] == date(2026, 9, 30)


def test_client_sends_bearer_token_only_to_the_tapetide_host_and_never_follows_redirects():
    log = []
    c = mock(log)
    c.get("/stocks/TCS/financials", section="quarterly")
    host, path, params, auth = log[0]
    assert host == "api.tapetide.com" and path == "/v1/stocks/TCS/financials" and params == {"section": "quarterly"}
    assert auth == "Bearer tpt_rt_secret"
    redirect = TapetideClient("t", transport=httpx.MockTransport(lambda r: httpx.Response(302, headers={"location": "https://evil.example/"})),
                              min_gap=0, sleep=lambda s: None)
    with pytest.raises(TapetideError):
        redirect.get("/stocks/TCS/financials")


def test_client_errors_never_contain_the_token():
    with pytest.raises(TapetideError) as e:
        mock(status=401).get("/stocks/TCS/financials")
    assert "token" in str(e.value).lower() and "tpt_rt_secret" not in str(e.value)
    with pytest.raises(TapetideError):
        TapetideClient("")


def test_rate_limit_waits_once_then_retries():
    calls, sleeps = [], []

    def handler(req):
        calls.append(1)
        return httpx.Response(429, json={"error": {"code": "rate", "message": "slow"}}) if len(calls) == 1 else httpx.Response(200, json=QUARTERLY)
    c = TapetideClient("t", transport=httpx.MockTransport(handler), min_gap=0, sleep=sleeps.append)
    assert c.get("/stocks/TCS/financials")["data"]
    assert len(calls) == 2 and sleeps and sleeps[-1] >= 1


def seed(session):
    inst = Instrument(isin="INE467B01029", nse_code="TCS", name="TCS")
    session.add(inst)
    session.flush()
    return inst


NOW = datetime(2026, 11, 30, 6, 0, tzinfo=timezone.utc)


def test_update_company_stores_facts_tier2_with_filing_dates_and_is_idempotent(session):
    inst = seed(session)
    c = mock()
    r1 = tp.update_company(session, c, inst, now=NOW)
    assert r1["status"] == "ok" and r1["saved"] > 0
    facts = session.scalars(select(Fact).where(Fact.metric == "revenue", Fact.instrument_id == inst.id)).all()
    assert {(f.period_end, f.available_from) for f in facts} == {(date(2026, 6, 30), date(2026, 7, 10)), (date(2026, 9, 30), date(2026, 10, 9))}
    src = session.get(Source, facts[0].source_id)
    assert src.tier == 2 and src.type == "financials" and src.url.startswith("https://api.tapetide.com/")
    r2 = tp.update_company(session, c, inst, now=NOW)
    assert r2["saved"] == 0
    assert session.scalars(select(Fact).where(Fact.metric == "revenue")).all().__len__() == 2


def test_update_company_reports_error_for_one_company_without_raising(session):
    inst = seed(session)
    r = tp.update_company(session, mock(status=404), inst, now=NOW)
    assert r["status"] == "error" and "404" in r["error"]


def test_runtime_command_loads_facts_and_prints_one_line_per_company(session, capsys):
    from ier.runtime import __main__ as rt
    seed(session)
    session.commit()

    class Factory:
        def __enter__(self): return session
        def __exit__(self, *a): return False
    code = rt._tapetide_financials(type("A", (), {"symbols": "tcs"})(), lambda: Factory(), client=mock())
    out = capsys.readouterr().out
    assert code == 0 and "TCS" in out and "1 of 1 companies loaded" in out
    assert "tpt_rt_secret" not in out


def test_runtime_command_without_token_says_what_to_set(monkeypatch, capsys):
    from ier.runtime import __main__ as rt
    monkeypatch.delenv("IER_TAPETIDE_TOKEN", raising=False)
    assert rt._tapetide_financials(type("A", (), {"symbols": None})(), lambda: None) == 1
    assert "IER_TAPETIDE_TOKEN" in capsys.readouterr().out

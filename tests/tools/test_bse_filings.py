from datetime import date, datetime, timezone

import httpx
import pytest
from sqlalchemy import select

from ier.db.models import Instrument
from ier.tools import bse_filings as bf

NOW = datetime(2026, 11, 30, 8, 0, tzinfo=timezone.utc)
PDF = b"%PDF-1.7\n" + b"x" * 100


def row(sub="Financial Results", head="Financial Results for the quarter and six-month period ended September 30, 2026",
        att="aaa.pdf", dt="2026-10-08T15:43:50.523"):
    return {"SCRIP_CD": 532540, "NEWSSUB": head, "HEADLINE": head, "DT_TM": dt, "NEWS_DT": dt, "SUBCATNAME": sub,
            "ATTACHMENTNAME": att, "PDFFLAG": 1, "Fld_Attachsize": 1000}


def test_period_comes_from_the_quarter_end_date_in_the_subject():
    assert bf.period_from_subject("Financial Results for the quarter ended June 30, 2026") == "Q1FY27"
    assert bf.period_from_subject("Results For The Quarter And Six-Month Period Ended September 30, 2026 And Dividend") == "Q2FY27"
    assert bf.period_from_subject("Audited results for the year ended March 31, 2026") == "Q4FY26"
    assert bf.period_from_subject("Intimation of board meeting") is None


def test_parse_keeps_only_financial_results_with_a_pdf_and_a_period():
    raw = {"Table": [row(), row(sub="Board Meeting"), row(att=""), row(head="Financial Results (revised)"), "junk"]}
    got = bf.parse_items(raw)
    assert got == [{"period": "Q2FY27", "published": date(2026, 10, 8),
                    "url": "https://www.bseindia.com/xml-data/corpfiling/AttachLive/aaa.pdf"}]


def test_attachment_names_cannot_escape_the_allowed_path():
    assert bf.parse_items({"Table": [row(att="../../x.pdf")]}) == []
    assert bf.parse_items({"Table": [row(att="a/b.pdf")]}) == []


def make_client(log=None, listing=None, pdf=PDF, status=200):
    def handler(req: httpx.Request) -> httpx.Response:
        if log is not None:
            log.append(str(req.url))
        if req.url.host == "api.bseindia.com":
            if status != 200:
                return httpx.Response(status)
            page = int(req.url.params.get("pageno", 1))
            return httpx.Response(200, json={"Table": (listing if listing is not None else [row()]) if page == 1 else []})
        return httpx.Response(200, content=pdf)
    return bf.BseClient(transport=httpx.MockTransport(handler), min_gap=0, sleep=lambda s: None)


def test_update_writes_pdf_in_the_filings_layout_and_second_run_changes_nothing(tmp_path):
    c = make_client()
    r = bf.update_filings_for({"532540": "INE467B01029"}, c, str(tmp_path), now=NOW)
    assert r[0]["status"] == "written" and r[0]["files"] == 1
    assert (tmp_path / "INE467B01029" / "results__Q2FY27__2026-10-08.pdf").read_bytes() == PDF
    r2 = bf.update_filings_for({"532540": "INE467B01029"}, c, str(tmp_path), now=NOW)
    assert r2[0]["status"] == "unchanged"


def test_non_pdf_download_is_not_saved(tmp_path):
    r = bf.update_filings_for({"532540": "INE467B01029"}, make_client(pdf=b"<html>no</html>"), str(tmp_path), now=NOW)
    assert r[0]["status"] == "error" and not list(tmp_path.rglob("*.pdf"))


def test_blocked_session_ends_the_run(tmp_path):
    r = bf.update_filings_for({"532540": "A" * 12, "500325": "B" * 12}, make_client(status=403), str(tmp_path), now=NOW)
    assert [x["status"] for x in r] == ["blocked", "blocked"]


def test_requests_only_go_to_bse_hosts_and_redirects_are_refused():
    c = bf.BseClient(transport=httpx.MockTransport(lambda r: httpx.Response(302, headers={"location": "https://evil.example/"})),
                     min_gap=0, sleep=lambda s: None)
    with pytest.raises(bf.BseError):
        c.list_results("532540", date(2026, 10, 1), date(2026, 11, 30))
    assert not bf.host_allowed("https://evil.example/a.pdf") and bf.host_allowed("https://www.bseindia.com/a.pdf")


def test_company_without_a_bse_code_is_reported_not_crashed(session, tmp_path):
    session.add_all([Instrument(isin="INE467B01029", nse_code="TCS", bse_code="532540", name="TCS"),
                     Instrument(isin="INE000000001", nse_code="NOBSE", name="No BSE")])
    session.flush()
    res = bf.update_filings(session, make_client(), str(tmp_path), now=NOW)
    by = {r["symbol"]: r for r in res}
    assert by["TCS"]["status"] == "written" and by["NOBSE"]["status"] == "error" and "BSE code" in by["NOBSE"]["error"]


def test_runtime_command_prints_one_line_per_company(session, tmp_path, capsys, monkeypatch):
    from ier.runtime import __main__ as rt
    from ier.tools import exchange_filings
    monkeypatch.setattr(exchange_filings, "load_config", lambda *a, **k: {"local_dir": str(tmp_path)})
    session.add(Instrument(isin="INE467B01029", nse_code="TCS", bse_code="532540", name="TCS"))
    session.commit()

    class F:
        def __enter__(self): return session
        def __exit__(self, *a): return False
    code = rt._bse_filings(type("A", (), {"symbols": "tcs"})(), lambda: F(), client=make_client(), now_fn=lambda: NOW)
    out = capsys.readouterr().out
    assert code == 0 and "TCS" in out and "written" in out


def test_client_uses_the_plain_headers_that_worked_from_the_server():
    seen = {}

    def handler(req):
        seen.update(req.headers)
        return httpx.Response(200, json={"Table": []})
    bf.BseClient(transport=httpx.MockTransport(handler), min_gap=0, sleep=lambda s: None).list_results(
        "532540", date(2026, 10, 1), date(2026, 11, 30))
    assert seen["user-agent"] == "Mozilla/5.0" and seen["referer"] == "https://www.bseindia.com/"


SCRIPS = [{"SCRIP_CD": "532540", "ISIN_NUMBER": "INE467B01029"}, {"SCRIP_CD": 500875, "ISIN_NUMBER": "INE154A01025"},
          {"SCRIP_CD": "500087", "ISIN_NUMBER": "INE059A01026"}, {"SCRIP_CD": "999999", "ISIN_NUMBER": "INE0UNKNOWN0"}, {"junk": 1}]


def test_load_bse_codes_fills_only_missing_codes_by_isin(session):
    session.add_all([Instrument(isin="INE467B01029", nse_code="TCS", bse_code="111111", name="TCS"),
                     Instrument(isin="INE154A01025", nse_code="ITC", name="ITC"),
                     Instrument(isin="INE059A01026", nse_code="CIPLA", name="Cipla"),
                     Instrument(isin="INE000000002", nse_code="NONE", name="Not on BSE list")])
    session.flush()
    c = bf.BseClient(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=SCRIPS)), min_gap=0, sleep=lambda s: None)
    res = bf.load_bse_codes(session, c)
    codes = {i.nse_code: i.bse_code for i in session.scalars(select(Instrument))}
    assert codes == {"TCS": "111111", "ITC": "500875", "CIPLA": "500087", "NONE": None}   # existing code never overwritten
    assert res == {"set": 2, "already": 1, "not_found": 1}


def test_a_short_first_page_ends_the_listing_without_asking_for_page_two():
    pages = []

    def handler(req: httpx.Request) -> httpx.Response:
        page = int(req.url.params.get("pageno", 1))
        pages.append(page)
        return httpx.Response(200, json={"Table": [row()]}) if page == 1 else httpx.Response(403, text="Access Denied")
    c = bf.BseClient(transport=httpx.MockTransport(handler), min_gap=0, sleep=lambda s: None)
    got = c.list_results("532540", date(2026, 6, 4), date(2026, 11, 30))
    assert pages == [1] and len(got) == 1


def test_a_403_on_a_later_page_ends_the_listing_but_on_page_one_still_blocks():
    def handler(req: httpx.Request) -> httpx.Response:
        page = int(req.url.params.get("pageno", 1))
        return httpx.Response(200, json={"Table": [row(att=f"p{i}.pdf") for i in range(50)]}) if page == 1 \
            else httpx.Response(403, text="Access Denied")
    c = bf.BseClient(transport=httpx.MockTransport(handler), min_gap=0, sleep=lambda s: None)
    assert len(c.list_results("532540", date(2026, 6, 4), date(2026, 11, 30))) == 50
    blocked = bf.BseClient(transport=httpx.MockTransport(lambda r: httpx.Response(403)), min_gap=0, sleep=lambda s: None)
    with pytest.raises(bf.BseBlocked):
        blocked.list_results("532540", date(2026, 6, 4), date(2026, 11, 30))


def test_cookies_set_by_bse_are_never_sent_back():
    """BSE's bot filter answers 403 to a request that carries the bm_s cookie it set on the first reply."""
    def handler(req: httpx.Request) -> httpx.Response:
        if "bm_s" in req.headers.get("cookie", ""):
            return httpx.Response(403, text="Access Denied")
        return httpx.Response(200, json={"Table": []}, headers={"set-cookie": "bm_s=abc; Path=/"})
    c = bf.BseClient(transport=httpx.MockTransport(handler), min_gap=0, sleep=lambda s: None)
    for _ in range(3):
        assert c.list_results("532540", date(2026, 6, 4), date(2026, 11, 30)) == []


def test_period_reads_day_first_ordinal_dates_and_quarter_labels():
    assert bf.period_from_subject("Financial Results For The Quarter And Half Year Ended 30Th September, 2026.") == "Q2FY27"
    assert bf.period_from_subject("Financial Results For Quarter Ended 30Th June, 2026") == "Q1FY27"
    assert bf.period_from_subject("Unaudited Results For The Quarter And Six Months Ended 30 September 2026") == "Q2FY27"
    assert bf.period_from_subject("Quarter Results For Q1 FY 2026-27") == "Q1FY27"
    assert bf.period_from_subject("Results for Q3 FY26") == "Q3FY26"
    assert bf.period_from_subject("Results for Q4 FY 2025-26") == "Q4FY26"
    assert bf.period_from_subject("Intimation of board meeting") is None


def test_a_skipped_attachment_is_reported_even_when_others_were_written(tmp_path):
    listing = [row(att="ok.pdf"), row(head="Financial Results for the quarter ended June 30, 2026", att="bad.pdf",
                                      dt="2026-07-09T10:00:00")]

    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.host == "api.bseindia.com":
            return httpx.Response(200, json={"Table": listing if req.url.params.get("pageno") == "1" else []})
        return httpx.Response(200, content=PDF if req.url.path.endswith("ok.pdf") else b"<html>no</html>")
    c = bf.BseClient(transport=httpx.MockTransport(handler), min_gap=0, sleep=lambda s: None)
    res = bf.update_filings_for({"532540": "INE467B01029"}, c, str(tmp_path), now=NOW)
    assert res[0]["status"] == "written" and res[0]["files"] == 1
    assert "1" in res[0]["error"] and "not downloadable" in res[0]["error"]


def test_an_old_attachment_missing_on_attachlive_is_fetched_from_attachhis():
    seen = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req.url.path)
        return httpx.Response(404, text="<html>nf</html>") if "/AttachLive/" in req.url.path else httpx.Response(200, content=PDF)
    c = bf.BseClient(transport=httpx.MockTransport(handler), min_gap=0, sleep=lambda s: None)
    assert c.download("https://www.bseindia.com/xml-data/corpfiling/AttachLive/old.pdf") == PDF
    assert seen == ["/xml-data/corpfiling/AttachLive/old.pdf", "/xml-data/corpfiling/AttachHis/old.pdf"]


def test_a_missing_file_on_both_paths_is_skipped_not_fatal():
    c = bf.BseClient(transport=httpx.MockTransport(lambda r: httpx.Response(404)), min_gap=0, sleep=lambda s: None)
    assert c.download("https://www.bseindia.com/xml-data/corpfiling/AttachLive/gone.pdf") is None


def test_a_throttled_400_is_retried_with_a_pause_then_succeeds():
    calls, pauses = [], []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(400) if len(calls) == 1 else httpx.Response(200, json={"Table": []})
    c = bf.BseClient(transport=httpx.MockTransport(handler), min_gap=0, sleep=pauses.append)
    assert c.list_results("500875", date(2026, 6, 4), date(2026, 11, 30)) == []
    assert len(calls) == 2 and max(pauses) >= 2

import csv

import httpx
import pytest
from sqlalchemy import select

from ier.db.models import Instrument
from ier.taxonomy.loader import load_classification
from ier.tools import index_lists as il

IT_LIST = (
    "Company Name,Industry,Symbol,Series,ISIN Code\n"
    "Tata Consultancy Services Ltd.,Information Technology,TCS,EQ,INE467B01029\n"
    "Infosys Ltd.,Information Technology,INFY,EQ,INE009A01021\n"
    "Broken Row Ltd.,Information Technology,BRK,EQ,not-an-isin\n"
)


def test_parse_keeps_valid_isins_only():
    rows = il.parse_list(IT_LIST)
    assert [r["isin"] for r in rows] == ["INE467B01029", "INE009A01021"]
    assert rows[0]["nse_code"] == "TCS" and rows[0]["name"].startswith("Tata Consultancy")


def test_parse_tolerates_header_spacing_and_bom():
    text = "﻿Company Name , Industry , Symbol , Series , ISIN Code \nCipla Ltd.,Healthcare,CIPLA,EQ,INE059A01026\n"
    assert il.parse_list(text)[0]["isin"] == "INE059A01026"


def test_parse_rejects_file_without_isin_column():
    with pytest.raises(il.IndexListError, match="ISIN"):
        il.parse_list("Company Name,Symbol\nX,Y\n")


def test_classification_csv_uses_our_sector_names_and_loads(session, tmp_path):
    out = tmp_path / "c.csv"
    n = il.write_classification({"it": il.parse_list(IT_LIST)}, out)
    assert n == 2
    with open(out, newline="", encoding="utf-8") as fh:
        row = next(csv.DictReader(fh))
    assert row["macro_sector"] == "Information Technology" and row["sector"] == "Information Technology"
    assert row["exchange"] == "NSE" and row["industry"] == ""
    load_classification(out, session)
    assert session.scalars(select(Instrument.nse_code).where(Instrument.isin == "INE467B01029")).one() == "TCS"


def test_pharma_maps_to_existing_healthcare_sector(tmp_path):
    rows = il.parse_list("Company Name,Industry,Symbol,Series,ISIN Code\nCipla Ltd.,Healthcare,CIPLA,EQ,INE059A01026\n")
    out = tmp_path / "c.csv"
    il.write_classification({"pharma": rows}, out)
    with open(out, newline="", encoding="utf-8") as fh:
        assert next(csv.DictReader(fh))["macro_sector"] == "Healthcare"


def test_duplicate_isin_across_lists_written_once(tmp_path):
    row = il.parse_list(IT_LIST)[:1]
    out = tmp_path / "c.csv"
    assert il.write_classification({"it": row, "pharma": row}, out) == 1


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_fetch_downloads_from_archive_host():
    seen = []

    def handler(req):
        seen.append(str(req.url))
        return httpx.Response(200, text=IT_LIST)

    rows = il.fetch_list("it", client=_client(handler))
    assert len(rows) == 2
    assert seen == ["https://nsearchives.nseindia.com/content/indices/ind_niftyitlist.csv"]


def test_fetch_403_is_reported_as_blocked():
    with pytest.raises(il.IndexListBlocked):
        il.fetch_list("it", client=_client(lambda r: httpx.Response(403)))


def test_fetch_html_page_is_blocked_not_parsed():
    with pytest.raises(il.IndexListBlocked):
        il.fetch_list("it", client=_client(lambda r: httpx.Response(200, text="<html>denied</html>")))


def test_fetch_redirect_refused():
    with pytest.raises(il.IndexListError):
        il.fetch_list("it", client=_client(lambda r: httpx.Response(302, headers={"location": "https://evil.example/x"})))


def test_unknown_index_name():
    with pytest.raises(il.IndexListError, match="unknown index"):
        il.fetch_list("banks", client=_client(lambda r: httpx.Response(200, text=IT_LIST)))


def test_main_from_files_writes_csv(tmp_path, capsys):
    src = tmp_path / "it.csv"
    src.write_text(IT_LIST, encoding="utf-8")
    out = tmp_path / "out.csv"
    assert il.main(["--from-file", f"it={src}", "--out", str(out)]) == 0
    assert "2 companies" in capsys.readouterr().out and out.exists()


def test_main_blocked_exits_nonzero_and_writes_nothing(tmp_path, capsys):
    out = tmp_path / "out.csv"
    code = il.main(["--index", "it", "--out", str(out)],
                   client=_client(lambda r: httpx.Response(403)))
    assert code == 2 and not out.exists()
    assert "blocked" in capsys.readouterr().out.lower()


BROAD = (
    "Company Name,Industry,Symbol,Series,ISIN Code\n"
    "Coforge Ltd.,Information Technology,COFORGE,EQ,INE591G01025\n"
    "Cipla Ltd.,Healthcare,CIPLA,EQ,INE059A01026\n"
    "Dabur India Ltd.,Fast Moving Consumer Goods,DABUR,EQ,INE016A01026\n"
    "HDFC Bank Ltd.,Financial Services,HDFCBANK,EQ,INE040A01034\n"
)


def test_parse_keeps_industry_column():
    assert [r["industry"] for r in il.parse_list(BROAD)][:2] == ["Information Technology", "Healthcare"]


def test_filter_sectors_keeps_only_our_three_and_sets_macro():
    kept = il.filter_sectors(il.parse_list(BROAD))
    assert [r["nse_code"] for r in kept] == ["COFORGE", "CIPLA", "DABUR"]
    assert [r["macro"] for r in kept] == ["Information Technology", "Healthcare", "Fast Moving Consumer Goods"]


def test_filter_sectors_ignores_case_and_spacing():
    rows = [{"isin": "INE059A01026", "nse_code": "CIPLA", "name": "Cipla", "industry": "  HEALTHCARE "}]
    assert il.filter_sectors(rows)[0]["macro"] == "Healthcare"


def test_broad_from_file_writes_only_three_sectors(tmp_path, capsys):
    src = tmp_path / "n500.csv"
    src.write_text(BROAD, encoding="utf-8")
    out = tmp_path / "out.csv"
    assert il.main(["--from-file", f"nifty500={src}", "--out", str(out)]) == 0
    with open(out, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert sorted(r["macro_sector"] for r in rows) == ["Fast Moving Consumer Goods", "Healthcare", "Information Technology"]
    assert "3 companies" in capsys.readouterr().out


def test_broad_flag_fetches_both_broad_lists_from_archive_host():
    seen = []

    def handler(req):
        seen.append(req.url.path)
        return httpx.Response(200, text=BROAD)

    import tempfile, pathlib
    out = pathlib.Path(tempfile.mkdtemp()) / "o.csv"
    assert il.main(["--broad", "--out", str(out)], client=_client(handler)) == 0
    assert seen == ["/content/indices/ind_nifty500list.csv", "/content/indices/ind_niftymicrocap250_list.csv"]
    assert len(list(csv.DictReader(open(out, newline="", encoding="utf-8")))) == 3  # duplicates across lists collapse


def test_sector_names_stay_in_sync_with_index_mapping():
    assert set(il.SECTOR_BY_INDUSTRY.values()) == {m for _, m in il.INDEXES.values()}

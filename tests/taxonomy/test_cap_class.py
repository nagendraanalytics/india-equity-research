from pathlib import Path

import pytest
from sqlalchemy import select

from ier.db.models import Instrument
from ier.taxonomy.cap_class import CapLoad, load_cap_class
from ier.taxonomy.loader import load_classification

SAMPLE = Path(__file__).resolve().parents[1] / "fixtures" / "classification_sample.csv"
TCS, INFY = "INE467B01029", "INE009A01021"


def _csv(tmp_path, text):
    p = tmp_path / "cap.csv"
    p.write_text(text, encoding="utf-8")
    return p


def _cap(session, isin):
    return session.scalars(select(Instrument.cap_class).where(Instrument.isin == isin)).one()


def test_simple_headers_set_cap_class(session, tmp_path):
    load_classification(SAMPLE, session)
    res = load_cap_class(_csv(tmp_path, f"isin,cap_class\n{TCS},Large\n{INFY},Mid\n"), session)
    assert res == CapLoad(updated=2, unknown_isins=[])
    assert _cap(session, TCS) == "Large"
    assert _cap(session, INFY) == "Mid"


def test_amfi_style_headers_and_labels(session, tmp_path):
    load_classification(SAMPLE, session)
    text = "Sr. No.,Company name,ISIN,Categorization\n1,TCS,INE467B01029,Large Cap\n2,Infosys,INE009A01021,Small Cap\n"
    load_cap_class(_csv(tmp_path, text), session)
    assert _cap(session, TCS) == "Large"
    assert _cap(session, INFY) == "Small"


def test_unknown_isin_reported_not_created(session, tmp_path):
    load_classification(SAMPLE, session)
    res = load_cap_class(_csv(tmp_path, f"isin,cap_class\n{TCS},Large\nINE000ZZ99999,Mid\n"), session)
    assert res.updated == 1
    assert res.unknown_isins == ["INE000ZZ99999"]
    assert session.scalars(select(Instrument).where(Instrument.isin == "INE000ZZ99999")).one_or_none() is None


def test_bad_label_rejected_and_nothing_written(session, tmp_path):
    load_classification(SAMPLE, session)
    with pytest.raises(ValueError, match="line 3"):
        load_cap_class(_csv(tmp_path, f"isin,cap_class\n{TCS},Large\n{INFY},Jumbo\n"), session)
    assert _cap(session, TCS) is None


def test_missing_columns_rejected(session, tmp_path):
    with pytest.raises(ValueError, match="isin"):
        load_cap_class(_csv(tmp_path, "name,cap_class\nTCS,Large\n"), session)


def test_reload_changes_class_and_blank_never_clears(session, tmp_path):
    load_classification(SAMPLE, session)
    load_cap_class(_csv(tmp_path, f"isin,cap_class\n{TCS},Large\n"), session)
    load_cap_class(_csv(tmp_path, f"isin,cap_class\n{TCS},Mid\n"), session)
    assert _cap(session, TCS) == "Mid"
    load_cap_class(_csv(tmp_path, f"isin,cap_class\n{TCS},\n"), session)
    assert _cap(session, TCS) == "Mid"


AMFI_HEADER = ("Sr. No.,Company name,ISIN,BSE Symbol,BSE 6 month Avg Total Market Cap in (Rs. Crs.),NSE Symbol,"
               "NSE 6 month Avg Total Market Cap (Rs. Crs.),MSEI Symbol,MSEI 6 month Avg Total Market Cap in (Rs Crs.),"
               "Average of All Exchanges (Rs. Cr.),Categorization as per SEBI Circular dated Oct 6, 2017")


def test_real_amfi_header_with_title_rows_above(session, tmp_path):
    load_classification(SAMPLE, session)
    text = ("Average Market Capitalization of listed companies,,,,,,,,,,\n"
            "For the six months ended 30 June 2026,,,,,,,,,,\n"
            + AMFI_HEADER + "\n"
            f'1,Tata Consultancy Services Ltd,{TCS},TCS,"1,00,000.00",TCS,"1,00,000.00",,-,"1,00,000.00",Large Cap\n'
            f'2,Infosys Ltd,{INFY},INFY,"50,000.00",INFY,"50,000.00",,-,"50,000.00",Mid Cap\n')
    res = load_cap_class(_csv(tmp_path, text), session)
    assert res.updated == 2
    assert _cap(session, TCS) == "Large" and _cap(session, INFY) == "Mid"


def test_error_line_numbers_count_title_rows(session, tmp_path):
    text = f"Title row\n{AMFI_HEADER}\n1,X,{TCS},,,,,,,,Jumbo Cap\n"
    with pytest.raises(ValueError, match="line 3"):
        load_cap_class(_csv(tmp_path, text), session)


def test_no_header_row_anywhere_rejected(session, tmp_path):
    with pytest.raises(ValueError, match="isin"):
        load_cap_class(_csv(tmp_path, "a,b\n1,2\n"), session)

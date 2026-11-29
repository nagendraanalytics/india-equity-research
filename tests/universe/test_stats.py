from datetime import date

from sqlalchemy import select

from ier.db.models import Instrument
from ier.taxonomy.loader import load_classification
from ier.universe import stats
from pathlib import Path

SAMPLE = Path(__file__).resolve().parents[1] / "fixtures" / "classification_sample.csv"
TCS, INFY = "INE467B01029", "INE009A01021"

EQUITY_L = (
    "SYMBOL,NAME OF COMPANY, SERIES, DATE OF LISTING, PAID UP VALUE, MARKET LOT, ISIN NUMBER, FACE VALUE\n"
    "TCS,Tata Consultancy Services Limited,EQ,25-AUG-2004,1,1,INE467B01029,1\n"
    "NEWCO,New Co Ltd,EQ,01-JAN-2026,10,1,INE000ZZ99999,10\n"
)


def _inst(session, isin):
    return session.scalars(select(Instrument).where(Instrument.isin == isin)).one()


def test_load_listing_dates_sets_date_and_reports_unknown(session, tmp_path):
    load_classification(SAMPLE, session)
    f = tmp_path / "EQUITY_L.csv"
    f.write_text(EQUITY_L, encoding="utf-8")
    res = stats.load_listing_dates(f, session)
    assert res.updated == 1 and res.unknown == 1
    assert _inst(session, TCS).listing_date == date(2004, 8, 25)


def test_load_listing_dates_without_isin_column_fails(session, tmp_path):
    f = tmp_path / "x.csv"
    f.write_text("SYMBOL,NAME\nTCS,Tata\n", encoding="utf-8")
    import pytest
    with pytest.raises(ValueError, match="ISIN"):
        stats.load_listing_dates(f, session)


def _prices(root, isin, rows):
    d = root / isin
    d.mkdir(parents=True)
    body = "date,close,volume\n" + "".join(f"{dt},{c},{v}\n" for dt, c, v in rows)
    (d / "prices__nse__2026-11-27.csv").write_text(body, encoding="utf-8")


def test_avg_daily_value_is_mean_of_last_n_sessions(session, tmp_path):
    load_classification(SAMPLE, session)
    rows = [(f"2026-11-{day:02d}", 100.0, 1000) for day in range(1, 11)]  # 100k each
    rows += [("2026-11-12", 200.0, 1000), ("2026-11-13", 200.0, 1000)]    # 200k each
    _prices(tmp_path, TCS, rows)
    assert stats.compute_avg_daily_value(session, str(tmp_path), sessions=2) == 1
    assert _inst(session, TCS).avg_daily_value == 200000.0


def test_avg_daily_value_skips_missing_file_and_missing_volume(session, tmp_path):
    load_classification(SAMPLE, session)
    _prices(tmp_path, INFY, [("2026-11-02", 100.0, "")])
    assert stats.compute_avg_daily_value(session, str(tmp_path)) == 0
    assert _inst(session, INFY).avg_daily_value is None
    assert _inst(session, TCS).avg_daily_value is None

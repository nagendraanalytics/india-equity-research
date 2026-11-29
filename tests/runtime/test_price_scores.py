from datetime import date, timedelta
from pathlib import Path

from sqlalchemy import select

from ier.db.models import AlgoScore, Instrument
from ier.runtime import price_scores
from ier.taxonomy.loader import load_classification
from tests.db.conftest import engine, session  # noqa: F401

SAMPLE = Path(__file__).resolve().parents[1] / "fixtures" / "classification_sample.csv"
TCS, INFY = "INE467B01029", "INE009A01021"


def _prices(root, isin, n=300):
    d = root / isin
    d.mkdir(parents=True)
    start = date.today() - timedelta(days=n)
    rows = ["Date,Open,High,Low,Close,Volume"]
    for i in range(n):
        c = 100 + i * 0.5
        rows.append(f"{(start + timedelta(days=i)).isoformat()},{c},{c},{c},{c},1000")
    (d / f"prices__nse__{date.today().isoformat()}.csv").write_text("\n".join(rows), encoding="utf-8")


def test_scores_companies_with_prices_and_counts_the_rest(session, tmp_path):
    load_classification(SAMPLE, session)
    _prices(tmp_path, TCS)
    res = price_scores.score_all(session, str(tmp_path))
    assert res.scored == 1 and res.no_prices >= 1
    tcs_id = session.scalars(select(Instrument.id).where(Instrument.isin == TCS)).one()
    assert session.scalars(select(AlgoScore).where(AlgoScore.instrument_id == tcs_id)).first() is not None
    infy_id = session.scalars(select(Instrument.id).where(Instrument.isin == INFY)).one()
    assert session.scalars(select(AlgoScore).where(AlgoScore.instrument_id == infy_id)).first() is None


def test_sector_filter_limits_companies(session, tmp_path):
    load_classification(SAMPLE, session)
    _prices(tmp_path, TCS)
    res = price_scores.score_all(session, str(tmp_path), macro_sector="No Such Sector")
    assert res.scored == 0 and res.no_prices == 0


def test_scoring_also_stores_last_close_and_daily_and_monthly_change(session, tmp_path):
    load_classification(SAMPLE, session)
    _prices(tmp_path, TCS)                       # close = 100 + 0.5 per day, 300 days
    price_scores.score_all(session, str(tmp_path))
    i = session.scalars(select(Instrument).where(Instrument.isin == TCS)).one()
    assert i.last_close == 249.5
    assert i.price_asof == date.today() - timedelta(days=1)
    assert round(i.chg_1d_pct, 2) == round((249.5 / 249.0 - 1) * 100, 2)
    assert round(i.chg_1m_pct, 2) == round((249.5 / 239.0 - 1) * 100, 2)   # 21 sessions back


def test_change_is_missing_with_a_single_bar(session, tmp_path):
    load_classification(SAMPLE, session)
    _prices(tmp_path, TCS, n=1)
    price_scores.score_all(session, str(tmp_path))
    i = session.scalars(select(Instrument).where(Instrument.isin == TCS)).one()
    assert i.last_close is not None and i.chg_1d_pct is None and i.chg_1m_pct is None


def test_scoring_writes_equal_weight_market_index_series(session, tmp_path):
    from ier.db.models import SeriesPoint
    load_classification(SAMPLE, session)
    _prices(tmp_path, TCS)
    _prices(tmp_path, INFY)
    session.scalars(select(Instrument).where(Instrument.isin == TCS)).one().cap_class = "Large"
    session.scalars(select(Instrument).where(Instrument.isin == INFY)).one().cap_class = "Mid"
    session.flush()
    price_scores.score_all(session, str(tmp_path))
    ids = {r for r in session.scalars(select(SeriesPoint.series_id).distinct())}
    assert {"ier_market_all", "ier_market_large", "ier_market_mid"} <= ids and "ier_market_small" not in ids
    first = session.scalars(select(SeriesPoint.value).where(SeriesPoint.series_id == "ier_market_all")
                            .order_by(SeriesPoint.day)).first()
    assert first == 100.0
    price_scores.score_all(session, str(tmp_path))          # repeat is idempotent
    assert session.scalars(select(SeriesPoint).where(SeriesPoint.series_id == "ier_market_all")).all().__len__() <= 260

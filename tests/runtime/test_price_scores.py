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

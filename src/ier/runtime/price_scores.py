"""Score every company from its stored price file with the algorithm library. No LLM, no filings.

The company run does this inside its technicals step; this does only that step for every company
(or one sector) so price-based scores exist for the whole list without spending model quota.
Companies without a price file are counted, never failed.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from ier.algos.config import load_algo_config
from ier.algos.runner import run_algorithms
from ier.algos.series import load_index_bars, load_price_bars
from ier.algos.store import eps_quarters, peer_momentum, save_results
from ier.db.models import Instrument, SeriesPoint
from ier.universe.market_index import equal_weight_index


@dataclass
class PriceScoreResult:
    scored: int
    no_prices: int


def score_all(session: Session, local_dir: str, macro_sector: str | None = None,
              today: date | None = None) -> PriceScoreResult:
    cfg = load_algo_config()
    stmt = select(Instrument).order_by(Instrument.id)
    if macro_sector:
        stmt = stmt.where(Instrument.macro_sector == macro_sector)
    scored = missing = 0
    groups: dict[str, list] = {}
    run_id = f"price-scores-{(today or date.today()).isoformat()}"
    peers: dict[str, dict] = {}
    for inst in session.scalars(stmt).all():
        bars, _ = load_price_bars(inst.isin, local_dir)
        if not bars:
            missing += 1
            continue
        macro = inst.macro_sector
        index_id = cfg["sector_index"].get(macro) if macro else None
        if macro and macro not in peers:
            peers[macro] = peer_momentum(session, macro)
        with session.begin_nested():
            results = run_algorithms(
                bars, inst.isin, cfg, today=today or date.today(),
                index_bars=load_index_bars(session, index_id) if index_id else None,
                peer_momentum=peers.get(macro),
                eps_q=eps_quarters(session, inst.id, today or date.today()))
            save_results(session, inst.id, bars[-1].day, results, None, run_id)
        last = bars[-1]
        inst.last_close, inst.price_asof = last.close, last.day
        inst.chg_1d_pct = (last.close / bars[-2].close - 1) * 100 if len(bars) >= 2 else None
        inst.chg_1m_pct = (last.close / bars[-22].close - 1) * 100 if len(bars) >= 22 else None
        groups.setdefault("all", []).append(bars)
        if inst.cap_class:
            groups.setdefault(inst.cap_class.lower(), []).append(bars)
        scored += 1
    for name, members in groups.items():
        _store_index(session, f"ier_market_{name}", equal_weight_index(members, days=INDEX_DAYS))
    return PriceScoreResult(scored=scored, no_prices=missing)


INDEX_DAYS = 260
INDEX_SOURCE = "ier-equal-weight"


def _store_index(session: Session, series_id: str, points: list) -> None:
    session.query(SeriesPoint).filter(SeriesPoint.series_id == series_id).delete()
    for day, value in points:
        session.add(SeriesPoint(series_id=series_id, day=day, value=round(value, 4), source_id=INDEX_SOURCE))
    session.flush()

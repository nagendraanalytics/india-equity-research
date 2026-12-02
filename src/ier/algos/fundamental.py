"""Phase-2 value and quality algorithms. Registered now so the catalogue is complete; each reports what it needs."""
from __future__ import annotations

from ier.algos.core import AlgoResult, Ctx, linear_score
from ier.algos.registry import Algorithm, register

_PHASE2 = [
    ("piotroski_f", "Piotroski F-score", "needs two years of statements (profit, cash flow, leverage, shares, margins)", "Nine yes/no financial-health checks."),
    ("altman_z", "Altman Z-score", "needs balance sheet and income statement totals", "Distress score from working capital, retained earnings, profit, equity and sales ratios."),
    ("magic_formula", "Magic formula rank", "needs EBIT, enterprise value and capital employed for the sector", "Combined rank of earnings yield and return on capital."),
    ("dupont_roe", "DuPont return on equity", "needs net profit, sales, assets and equity", "Return on equity split into margin, turnover and leverage."),
    ("graham_number", "Graham number", "needs earnings per share and book value per share", "Square root of 22.5 x EPS x book value per share, compared with price."),
]


PE_BAND = (60.0, 10.0)      # PLACEHOLDER, uncalibrated: worst, best (lower P/E scores higher)
YIELD_BAND = (0.0, 8.0)     # PLACEHOLDER, uncalibrated: earnings yield percent
PEG_BAND = (3.0, 0.5)       # PLACEHOLDER, uncalibrated: lower PEG scores higher


def _consecutive(eps_q, end: int, n: int = 4) -> list[float] | None:
    """The n quarters ending at index `end` (inclusive) if they are consecutive (about 3 months apart)."""
    if end + 1 < n:
        return None
    window = eps_q[end + 1 - n: end + 1]
    for (a, _), (b, _) in zip(window, window[1:]):
        if not 80 <= (b - a).days <= 100:
            return None
    return [v for _, v in window]


def _price(ctx: Ctx) -> float:
    return ctx.bars[-1].close


def _ttm(ctx: Ctx) -> tuple[float | None, str]:
    if not ctx.eps_q:
        return None, "needs trailing four-quarter EPS"
    got = _consecutive(ctx.eps_q, len(ctx.eps_q) - 1)
    if got is None:
        return None, "needs four consecutive quarters of EPS"
    return sum(got), ""


def _pe(ctx: Ctx) -> AlgoResult:
    ttm, why = _ttm(ctx)
    if ttm is None:
        return AlgoResult(None, None, why)
    if ttm <= 0:
        return AlgoResult(None, None, f"trailing EPS is negative ({ttm:.2f}), so there is no meaningful P/E")
    pe = _price(ctx) / ttm
    return AlgoResult(round(linear_score(pe, *PE_BAND), 2), round(pe, 4), f"Price to earnings: {pe:.1f} on trailing EPS {ttm:.2f}")


def _yield(ctx: Ctx) -> AlgoResult:
    ttm, why = _ttm(ctx)
    if ttm is None:
        return AlgoResult(None, None, why)
    y = ttm / _price(ctx) * 100
    return AlgoResult(round(linear_score(y, *YIELD_BAND), 2), round(y, 4), f"Earnings yield: {y:.2f}% on trailing EPS {ttm:.2f}")


def _peg(ctx: Ctx) -> AlgoResult:
    q = ctx.eps_q or []
    now = _consecutive(q, len(q) - 1)
    before = _consecutive(q, len(q) - 5) if len(q) >= 8 else None
    if now is None or before is None:
        return AlgoResult(None, None, "needs eight consecutive quarters of EPS")
    ttm, prior = sum(now), sum(before)
    if ttm <= 0 or prior <= 0:
        return AlgoResult(None, None, "trailing EPS is zero or negative, so there is no meaningful PEG")
    growth = (ttm / prior - 1) * 100
    if growth <= 0:
        return AlgoResult(None, None, f"earnings growth is {growth:.1f}%, so there is no meaningful PEG")
    peg = (_price(ctx) / ttm) / growth
    return AlgoResult(round(linear_score(peg, *PEG_BAND), 2), round(peg, 4),
                      f"PEG: {peg:.2f} (P/E {_price(ctx) / ttm:.1f}, trailing EPS growth {growth:.1f}%)")


def _stub(need_text: str):
    return lambda ctx: AlgoResult(None, None, need_text)


for _id, _name, _need, _desc in _PHASE2:
    register(Algorithm(_id, _name, "value_quality", "long", 0, _desc, _stub(_need), None))


for _id, _name, _desc, _fn in (
    ("pe_ratio", "Price to earnings", "Price divided by trailing twelve-month earnings per share.", _pe),
    ("earnings_yield", "Earnings yield", "Trailing earnings per share divided by price.", _yield),
    ("peg", "PEG ratio", "Price to earnings divided by trailing earnings growth.", _peg),
):
    register(Algorithm(_id, _name, "value_quality", "long", 4, _desc, _fn, None))

from datetime import date, timedelta

from ier.algos import registry
from ier.algos.core import Bar, Ctx
from ier.algos.runner import load_all

load_all()


def _ctx(eps_q, price=100.0):
    bars = [Bar(date(2026, 11, 1) + timedelta(days=i), price, 1000) for i in range(5)]
    return Ctx(bars=bars, isin="X", cfg={}, eps_q=eps_q)


def _q(vals, last_end=date(2026, 9, 30)):
    """Quarterly EPS list, oldest first, ending at last_end, one quarter apart."""
    ends = []
    d = last_end
    for _ in vals:
        ends.append(d)
        m = d.month - 3
        y = d.year
        if m <= 0:
            m += 12
            y -= 1
        day = 30 if m in (6, 9) else 31
        d = date(y, m, day)
    return list(zip(reversed(ends), vals))


def test_pe_uses_trailing_four_quarters():
    r = registry.get("pe_ratio").compute(_ctx(_q([5, 5, 5, 5]), price=200.0))   # TTM 20 -> PE 10
    assert r.value == 10.0 and r.score is not None and "10.0" in r.reason


def test_earnings_yield_is_ttm_eps_over_price():
    r = registry.get("earnings_yield").compute(_ctx(_q([2, 2, 2, 2]), price=100.0))  # 8%
    assert r.value == 8.0 and r.score == 100.0


def test_loss_making_has_no_pe_but_a_negative_yield():
    pe = registry.get("pe_ratio").compute(_ctx(_q([-1, -1, -1, -1])))
    assert pe.score is None and "negative" in pe.reason
    ey = registry.get("earnings_yield").compute(_ctx(_q([-1, -1, -1, -1])))
    assert ey.value == -4.0 and ey.score == 0.0


def test_needs_four_consecutive_quarters():
    r = registry.get("pe_ratio").compute(_ctx(_q([5, 5, 5])))
    assert r.score is None and "four" in r.reason
    gap = [(date(2025, 3, 31), 5.0), (date(2025, 9, 30), 5.0), (date(2025, 12, 31), 5.0), (date(2026, 3, 31), 5.0)]
    assert registry.get("pe_ratio").compute(_ctx(gap)).score is None
    assert registry.get("pe_ratio").compute(_ctx(None)).score is None


def test_peg_needs_eight_quarters_and_positive_growth():
    # prior TTM 16, latest TTM 20 -> growth 25%; PE at price 200 = 10 -> PEG 0.4
    r = registry.get("peg").compute(_ctx(_q([4, 4, 4, 4, 5, 5, 5, 5]), price=200.0))
    assert r.value == 0.4 and r.score == 100.0
    flat = registry.get("peg").compute(_ctx(_q([5, 5, 5, 5, 5, 5, 5, 5]), price=200.0))
    assert flat.score is None and "growth" in flat.reason
    assert registry.get("peg").compute(_ctx(_q([5, 5, 5, 5]))).score is None


def test_still_pending_ones_say_what_they_need():
    assert "balance sheet" in registry.get("altman_z").compute(_ctx(None)).reason

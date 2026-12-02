import math
import random
from datetime import date, timedelta

import pytest

from ier.algos import backtest as bt
from ier.algos.core import Bar


def bars_from(closes, start=date(2024, 1, 1)):
    return [Bar(start + timedelta(days=i), float(c)) for i, c in enumerate(closes)]


def trend(rate, n=200):
    return [100.0 * (1 + rate) ** i for i in range(n)]


def momentum20(bars, isin, index_bars):
    """Stub score: trailing 20-bar return (needs only bars up to the scoring date)."""
    if len(bars) < 21:
        return None
    return (bars[-1].close / bars[-21].close - 1) * 100


def universe(rates, n=200):
    return {f"INE{i:04d}": bars_from(trend(r, n)) for i, r in enumerate(rates)}


RATES = [-0.004 + 0.0008 * i for i in range(12)]    # 12 companies, steady trends from falling to rising


def test_momentum_that_persists_shows_top_bucket_beating_bottom():
    res = bt.backtest(universe(RATES), horizons=(21,), step=21, n_buckets=4, min_bars=25, min_names=8, score_fn=momentum20)
    h = res[21]
    assert h.observations > 0 and h.dates >= 3
    assert [b.bucket for b in h.buckets] == [1, 2, 3, 4]
    assert h.buckets[-1].mean_return > h.buckets[0].mean_return
    assert h.spread > 0 and h.hit_rate == 1.0 and h.ic == pytest.approx(1.0)


def test_a_score_that_points_the_wrong_way_gives_a_negative_spread():
    res = bt.backtest(universe(RATES), horizons=(21,), step=21, n_buckets=4, min_bars=25, min_names=8,
                      score_fn=lambda b, i, x: -momentum20(b, i, x) if len(b) >= 21 else None)
    assert res[21].spread < 0 and res[21].hit_rate == 0.0 and res[21].ic == pytest.approx(-1.0)


def test_scores_only_see_prices_up_to_the_scoring_date():
    seen = []
    full = universe(RATES)
    last_day = max(b[-1].day for b in full.values())

    def spy(bars, isin, index_bars):
        seen.append((bars[-1].day, len(bars)))
        return momentum20(bars, isin, index_bars)

    bt.backtest(full, horizons=(21,), step=21, min_bars=25, min_names=8, score_fn=spy)
    assert seen and all(day < last_day for day, _ in seen)               # never the full series
    assert all(n < 200 for _, n in seen)
    # and the figure changes nothing when later prices change
    changed = {k: v[:100] + [Bar(b.day, b.close * 5) for b in v[100:]] for k, v in full.items()}
    a = bt.scores_as_of(full, full["INE0000"][60].day, momentum20)
    b = bt.scores_as_of(changed, full["INE0000"][60].day, momentum20)
    assert a == b


def test_dates_with_too_few_companies_are_skipped_not_averaged():
    few = {k: v for k, v in list(universe(RATES).items())[:3]}
    res = bt.backtest(few, horizons=(21,), step=21, n_buckets=4, min_bars=25, min_names=8, score_fn=momentum20)
    assert res[21].dates == 0 and res[21].observations == 0
    assert res[21].spread is None and res[21].ic is None and res[21].hit_rate is None


def test_companies_without_a_score_or_without_future_prices_are_left_out():
    u = universe(RATES)
    u["SHORT"] = bars_from(trend(0.001, 30))                              # too short to score early
    res = bt.backtest(u, horizons=(21,), step=21, n_buckets=4, min_bars=25, min_names=8, score_fn=momentum20)
    assert res[21].observations > 0
    assert all(not math.isnan(b.mean_return) for b in res[21].buckets)


def test_forward_return_is_measured_in_trading_bars_after_the_scoring_date():
    u = {f"INE{i:04d}": bars_from([100.0] * 30 + [100.0 * (1 + r)] * 30) for i, r in enumerate([0.1] * 10)}
    got = bt.forward_returns(u, u["INE0000"][29].day, 21 - 1)
    # bar 29 is the last flat one; 20 bars later (index 49) every company is up 10%
    assert got["INE0000"] == pytest.approx(0.10)


def test_default_scoring_uses_the_real_algorithms_without_error():
    rnd = random.Random(7)
    u = {}
    for i in range(10):
        c, closes = 100.0, []
        for _ in range(420):
            c *= 1 + rnd.gauss(0.0004 * (i - 5), 0.012)
            closes.append(c)
        u[f"INE{i:04d}"] = bars_from(closes)
    res = bt.backtest(u, horizons=(21,), step=42, n_buckets=2, min_names=8)
    assert res[21].dates >= 1 and res[21].observations >= 8


def test_report_says_when_there_is_too_little_history_to_conclude():
    few = bt.HorizonResult(horizon_days=21, dates=2, observations=24, buckets=[], spread=1.0, ic=0.1, hit_rate=1.0)
    assert "too few" in bt.format_report({21: few}).lower()


# --- one algorithm at a time ---------------------------------------------------------------

def stub_results(bars, isin, index_bars):
    """Two pretend algorithms read from the same pass: one follows momentum, one points the wrong way."""
    m = momentum20(bars, isin, index_bars)
    return {"good": m, "wrong": None if m is None else -m, "silent": None}


def test_each_algorithm_gets_its_own_result_from_one_shared_pass():
    calls = []

    def counted(bars, isin, index_bars):
        calls.append((isin, bars[-1].day))
        return stub_results(bars, isin, index_bars)

    res = bt.per_algorithm(universe(RATES), horizons=(21,), step=21, n_buckets=4, min_bars=25, min_names=8, results_fn=counted)
    assert set(res) == {"good", "wrong", "silent"}
    assert res["good"][21].ic == pytest.approx(1.0) and res["good"][21].hit_rate == 1.0
    assert res["wrong"][21].ic == pytest.approx(-1.0) and res["wrong"][21].spread < 0
    assert res["silent"][21].dates == 0                                  # never scored: reported as empty, not invented
    assert len(calls) == len(set(calls))                                 # each company-date was computed once, not once per algorithm


def test_verdicts_are_rough_and_say_so():
    res = bt.per_algorithm(universe(RATES), horizons=(21, 63), step=21, n_buckets=4, min_bars=25, min_names=8, results_fn=stub_results)
    assert bt.verdict(res["good"][21]) == "points the right way"
    assert bt.verdict(res["wrong"][21]) == "points the wrong way"
    assert bt.verdict(res["silent"][21]) == "no scores"
    assert bt.verdict(bt.HorizonResult(21, 3, 60, [], 1.0, 0.5, 1.0)) == "too few dates"
    assert bt.verdict(bt.HorizonResult(21, 20, 600, [], 0.1, 0.01, 0.55)) == "no clear edge"
    text = bt.format_each(res, {"good": ("Good algo", "trend"), "wrong": ("Wrong algo", "trend"), "silent": ("Silent", "volume")}, step=21)
    assert "Good algo" in text and "points the right way" in text and "by chance" in text
    assert text.index("Good algo") < text.index("Wrong algo")            # best first

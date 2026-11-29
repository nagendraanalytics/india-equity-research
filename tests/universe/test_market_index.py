from datetime import date, timedelta

from ier.algos.core import Bar
from ier.universe.market_index import equal_weight_index

D = date(2026, 11, 2)


def _bars(closes, start=D):
    return [Bar(start + timedelta(days=i), c) for i, c in enumerate(closes)]


def test_equal_weight_index_chains_the_average_daily_return_from_100():
    out = equal_weight_index([_bars([100, 110, 121]), _bars([100, 100, 100])])
    assert [d for d, _ in out] == [D, D + timedelta(days=1), D + timedelta(days=2)]
    assert [round(v, 2) for _, v in out] == [100.0, 105.0, 110.25]


def test_a_company_missing_a_day_does_not_break_the_index():
    a = _bars([100, 110, 121])
    b = [Bar(D, 50), Bar(D + timedelta(days=2), 60)]          # no bar on day 2
    out = dict(equal_weight_index([a, b]))
    assert round(out[D + timedelta(days=1)], 2) == 110.0       # only A has a return that day
    assert round(out[D + timedelta(days=2)], 2) == round(110 * (1 + (0.10 + 0.20) / 2), 2)


def test_empty_or_single_bar_inputs_give_no_index():
    assert equal_weight_index([]) == []
    assert equal_weight_index([_bars([100])]) == []


def test_only_the_last_n_days_are_returned_and_rebased_to_100():
    out = equal_weight_index([_bars([100, 110, 121, 133.1])], days=2)
    assert len(out) == 2 and round(out[0][1], 2) == 100.0 and round(out[1][1], 2) == 110.0


def test_a_split_sized_jump_is_ignored_as_a_probable_corporate_action():
    out = equal_weight_index([_bars([100, 50, 51]), _bars([100, 101, 102])])   # first falls 50% (split)
    assert [round(v, 2) for _, v in out][1] == 101.0                           # only the second company counts that day

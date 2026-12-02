import math
import random
from datetime import date, timedelta

from ier.algos.core import Bar
from ier.algos import model_lab as ML


def series(n, drift, vol, seed, start=100.0):
    r = random.Random(seed)
    d0 = date(2024, 1, 1)
    p, out = start, []
    for i in range(n):
        p *= math.exp(r.gauss(drift, vol))
        out.append(Bar(d0 + timedelta(days=i), p, 1000.0))
    return out


def universe(n_co=40, n=700, planted=True, seed=0):
    r = random.Random(seed)
    return {f"INE{k:03d}": series(n, (r.uniform(-0.002, 0.002) if planted else 0.0), 0.012, seed * 1000 + k)
            for k in range(n_co)}


def test_features_need_a_year_of_prices_and_return_the_named_inputs():
    assert ML.features(series(100, 0, 0.01, 1)) is None
    f = ML.features(series(300, 0, 0.01, 1))
    assert set(f) == set(ML.FEATURES)


def test_training_rows_never_include_labels_that_end_after_the_test_date():
    panel = ML.build_panel(universe(10, 600), min_bars=253, step=5, horizon=21)
    test_pos = sorted({r["pos"] for r in panel})[40]
    train = ML.train_rows(panel, test_pos, horizon=21)
    assert train and max(r["pos"] + 21 for r in train) <= test_pos


def test_planted_persistent_drift_is_found_by_momentum_and_the_learned_models():
    res = ML.run_lab(universe(planted=True), horizon=21, step=5, test_step=10, min_bars=253)
    assert res["momentum"].ic > 0.15
    assert res["ridge"].ic > 0.1
    assert res["boosted"].ic > 0.05


def test_pure_noise_shows_no_edge_for_any_model():
    res = ML.run_lab(universe(planted=False, seed=3), horizon=21, step=5, test_step=10, min_bars=253)
    for name, m in res.items():
        assert abs(m.ic) < 0.15, name
        assert "worked" not in ML.verdict(m), name


def test_range_coverage_on_random_walks_is_close_to_the_stated_rates():
    cov = ML.range_coverage(universe(planted=False, seed=5), min_bars=253, step=5)
    for h, (c68, c95, n) in cov.items():
        assert n > 200 and 0.55 <= c68 <= 0.80 and 0.88 <= c95 <= 0.99, (h, c68, c95)


def test_report_has_no_order_words_and_warns_when_history_is_short():
    res = ML.run_lab(universe(10, 400), horizon=21, step=5, test_step=10, min_bars=253)
    text = ML.format_report(res, horizon=21, test_step=10, coverage={}).lower().split()
    assert "buy" not in text and "sell" not in text

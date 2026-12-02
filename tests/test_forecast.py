import math
import random

from ier.forecast import HORIZONS, forecast


def walk(n=300, vol=0.01, seed=1, start=100.0):
    r = random.Random(seed)
    out, p = [], start
    for _ in range(n):
        p *= math.exp(r.gauss(0, vol))
        out.append(p)
    return out


def test_ranges_widen_with_days_and_the_95_range_contains_the_68_range():
    f = forecast(walk())
    assert f["status"] == "ok" and [x["days"] for x in f["ranges"]] == list(HORIZONS)
    widths = [x["high_68"] - x["low_68"] for x in f["ranges"]]
    assert widths == sorted(widths) and widths[0] > 0
    for x in f["ranges"]:
        assert x["low_95"] < x["low_68"] < f["close"] < x["high_68"] < x["high_95"]


def test_a_calm_share_gets_a_narrower_range_than_a_bumpy_one():
    calm, bumpy = forecast(walk(vol=0.005)), forecast(walk(vol=0.02))
    assert calm["ranges"][0]["high_68"] - calm["ranges"][0]["low_68"] < bumpy["ranges"][0]["high_68"] - bumpy["ranges"][0]["low_68"]


def test_about_two_thirds_of_later_prices_land_inside_the_68_range():
    inside = total = 0
    for seed in range(40):
        c = walk(400, seed=seed)
        f = forecast(c[:300])
        x = f["ranges"][1]                      # 10 days
        later = c[300 + x["days"] - 1]
        total += 1
        inside += x["low_68"] <= later <= x["high_68"]
    assert 0.5 <= inside / total <= 0.85


def test_too_little_history_gives_no_ranges_and_no_order_words():
    f = forecast([100.0] * 20)
    assert f["status"] == "short_history" and f["ranges"] == []
    text = " ".join(forecast(walk())["lines"]).lower().split()
    assert "buy" not in text and "sell" not in text

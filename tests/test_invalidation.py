from datetime import date, timedelta

import pytest

from ier import invalidation as inv
from ier.algos.core import Bar


def bars(closes, start=date(2026, 1, 1)):
    return [Bar(start + timedelta(days=i), float(c)) for i, c in enumerate(closes)]


def test_review_level_is_the_nearest_reference_level_below_the_price():
    closes = [100.0] * 150 + [110.0] * 49 + [120.0]          # 200 closes, rising
    out = inv.price_levels(bars(closes))
    by_id = {x["id"]: x for x in out["levels"]}
    assert set(by_id) == {"sma50", "sma200", "low20", "low60"}
    assert by_id["sma200"]["value"] == pytest.approx((100 * 150 + 110 * 49 + 120) / 200)
    assert by_id["low20"]["value"] == 110.0
    assert out["status"] == "above"
    below = [x["value"] for x in out["levels"] if x["value"] < 120.0]
    assert out["review_level"]["value"] == max(below)
    assert out["review_level"]["distance_pct"] < 0
    assert "closes below" in out["note"] and "weakens" in out["note"]


def test_price_below_every_level_says_the_view_is_already_weak():
    closes = [200.0] * 199 + [100.0]
    out = inv.price_levels(bars(closes))
    assert out["status"] == "below_all" and out["review_level"] is None
    assert "already" in out["note"]


def test_levels_need_enough_history_and_none_means_no_data():
    short = inv.price_levels(bars([100.0 + i for i in range(30)]))
    assert {x["id"] for x in short["levels"]} == {"low20"}           # only what 30 closes can support
    none = inv.price_levels([])
    assert none["status"] == "no_data" and none["levels"] == [] and none["review_level"] is None
    assert inv.price_levels(bars([100.0] * 10))["status"] == "no_data"


def drv(metric, value, benchmark, comparison, effect, horizon="long", sub="quality"):
    return {"metric": metric, "value": value, "benchmark": benchmark, "comparison": comparison,
            "effect": effect, "horizon": horizon, "sub_score": sub, "score": 50 + effect, "weight": 1.0}


def test_long_term_watch_lists_only_strengths_and_says_which_way_they_would_turn():
    details = [drv("operating_margin", 30.0, 22.0, "higher_better", 8.0),
               drv("debt_equity", 0.02, 0.1, "lower_better", 3.0, sub="balance_sheet"),
               drv("revenue_growth", 4.0, 10.0, "higher_better", -6.0),           # a weakness: not listed
               drv("momentum_3m", 25.0, 10.0, "higher_better", 9.0, horizon="short")]   # short horizon: not listed
    out = inv.long_term_watch(details)
    assert [w["metric"] for w in out] == ["operating_margin", "debt_equity"]       # biggest strength first
    assert out[0]["turns_when"] == "falls below" and out[0]["gap"] == pytest.approx(8.0)
    assert out[1]["turns_when"] == "rises above" and out[1]["gap"] == pytest.approx(0.08)


def test_red_flag_watch_shows_thresholds_with_current_value_and_whether_it_has_triggered():
    flags = [{"metric": "promoter_pledging", "operator": "gt", "threshold": 25, "message": "x {value}"},
             {"metric": "interest_cover", "operator": "lt", "threshold": 2, "message": "y {value}"},
             {"metric": "debt_equity", "operator": "gte", "threshold": 1.5, "message": "z {value}"}]
    out = {w["metric"]: w for w in inv.red_flag_watch(flags, {"promoter_pledging": 30.0, "debt_equity": 0.2})}
    assert out["promoter_pledging"]["triggered"] is True and out["promoter_pledging"]["rule"] == "above 25"
    assert out["debt_equity"]["triggered"] is False and out["debt_equity"]["rule"] == "at or above 1.5"
    assert out["interest_cover"]["value"] is None and out["interest_cover"]["triggered"] is False
    assert out["interest_cover"]["rule"] == "below 2"

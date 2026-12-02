from datetime import date, timedelta

import pytest

from ier import price_read as pr
from ier.algos.core import Bar


def bars(closes, vols=None, start=date(2025, 1, 1)):
    return [Bar(start + timedelta(days=i), float(c), (vols[i] if vols else 1000)) for i, c in enumerate(closes)]


def test_a_steady_climb_reads_as_an_uptrend_near_the_high():
    out = pr.price_read(bars([100 + i * 0.5 for i in range(300)]))
    assert out["status"] == "ok"
    assert out["trend"]["state"] == "up" and "above its 50-day and 200-day averages" in out["trend"]["text"]
    assert out["returns"]["1m"] == pytest.approx(out["returns"]["1m"]) and out["returns"]["1m"] > 0
    assert out["range"]["position_pct"] == 100.0 and "at its 52-week high" in out["range"]["text"]
    assert out["lines"] and all(isinstance(t, str) for t in out["lines"])


def test_a_slide_reads_as_a_downtrend_and_reports_the_drawdown():
    out = pr.price_read(bars([200 - i * 0.4 for i in range(300)]))
    assert out["trend"]["state"] == "down" and "below its 50-day and 200-day averages" in out["trend"]["text"]
    assert out["range"]["position_pct"] == 0.0
    assert out["drawdown_pct"] < 0


def test_volume_today_is_compared_with_the_last_20_sessions():
    vols = [1000] * 299 + [3000]
    out = pr.price_read(bars([100 + (i % 5) for i in range(300)], vols))
    assert out["volume"]["ratio"] == pytest.approx(3000 / ((1000 * 19 + 3000) / 20), abs=0.01)
    assert "busier" in out["volume"]["text"]


def test_short_history_gives_only_what_it_can_and_says_so():
    out = pr.price_read(bars([100 + i for i in range(30)]))
    assert out["status"] == "short_history"
    assert out["trend"] is None and out["returns"]["1m"] is not None and out["returns"]["1y"] is None
    assert "need" in out["note"].lower()


def test_no_prices_is_no_data():
    out = pr.price_read([])
    assert out["status"] == "no_data" and out["lines"] == []


def test_wording_avoids_instruction_language():
    out = pr.price_read(bars([100 + i * 0.5 for i in range(300)]))
    text = " ".join(out["lines"]).lower()
    assert not any(w in text for w in ("buy", "sell", "order", "target"))


def test_uptrend_wording_does_not_overclaim():
    out = pr.price_read(bars([100 + i * 0.1 for i in range(260)]))
    t = out["trend"]["text"]
    assert "steady" not in t and "tends to continue" not in t.lower()
    assert "not a forecast" in t


def test_near_high_is_within_five_percent_of_the_52_week_high_not_only_exactly_at_it():
    from ier.price_read import near_high
    assert near_high({"drawdown_pct": -3.2}) is True
    assert near_high({"drawdown_pct": 0.0}) is True
    assert near_high({"drawdown_pct": -5.0}) is True
    assert near_high({"drawdown_pct": -5.1}) is False
    assert near_high({"drawdown_pct": None}) is False
    assert near_high({}) is False

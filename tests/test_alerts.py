from ier.alerts import price_alerts


def read(ret_1y=10.0, drawdown=-20.0, trend="mixed"):
    return {"returns": {"1y": ret_1y}, "drawdown_pct": drawdown, "trend": {"state": trend}}


def test_run_up_near_the_high_is_flagged():
    a = price_alerts("Gland", "accumulate", read(ret_1y=90, drawdown=-2))
    assert len(a) == 1 and "Gland" in a[0] and "52-week high" in a[0]


def test_weak_trend_on_a_company_we_rate_well_is_flagged():
    a = price_alerts("Infy", "accumulate", read(trend="down"))
    assert len(a) == 1 and "weak" in a[0]


def test_weak_trend_on_a_company_we_do_not_rate_well_is_quiet():
    assert price_alerts("Infy", "hold", read(trend="down")) == []


def test_new_red_flag_is_flagged_and_no_data_is_quiet():
    assert any("red flag" in x for x in price_alerts("X", "hold", read(), red_flags=["pledging high"]))
    assert price_alerts("X", "accumulate", {}) == []


def test_alert_wording_has_no_order_language():
    words = " ".join(price_alerts("A", "accumulate", read(90, -1, "down"), red_flags=["r"])).lower().split()
    assert "buy" not in words and "sell" not in words and "order" not in words

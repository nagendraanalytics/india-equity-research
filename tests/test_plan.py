from ier.plan import build_plan


def c(isin, sector="IT", score=80, price=100.0, **kw):
    d = dict(isin=isin, name=isin, sector=sector, price=price, rating="accumulate", confidence="high",
             long_score=score, red_flags=[], pledging=0.0, return_1y=10.0, near_high=False, stale=False)
    d.update(kw)
    return d


def picks(p):
    return {x["isin"]: x for x in p["picks"]}


def test_picks_best_per_sector_and_spreads_money_equally():
    cands = [c("A1", "IT", 90), c("A2", "IT", 80), c("A3", "IT", 70), c("B1", "Pharma", 85), c("B2", "Pharma", 75)]
    p = build_plan(cands, 50000, per_sector=2, cash_pct=10)
    assert set(picks(p)) == {"A1", "A2", "B1", "B2"}
    assert p["cash_reserved"] == 5000 and p["investable"] == 45000
    assert all(x["amount"] <= 11250 for x in p["picks"])           # 45000 / 4
    assert p["invested"] + p["cash_left"] == 50000
    assert all(x["shares"] == int(x["amount"] // 100) for x in p["picks"])


def test_filters_out_weak_risky_stale_and_pledged():
    cands = [c("OK"), c("HOLD", rating="hold"), c("LOW", confidence="low"), c("FLAG", red_flags=["x"]),
             c("STALE", stale=True), c("PLEDGE", pledging=30.0), c("NOPRICE", price=None)]
    p = build_plan(cands, 50000)
    assert set(picks(p)) == {"OK"}


def test_unknown_pledging_is_allowed_but_flagged():
    p = build_plan([c("U", pledging=None)], 50000)
    assert any("pledging" in t.lower() for t in picks(p)["U"]["cautions"])


def test_ran_up_stock_ranks_last_gets_half_and_a_caution():
    cands = [c("HOT", score=95, return_1y=93.0, near_high=True), c("CALM", score=70)]
    p = build_plan(cands, 50000, per_sector=1)
    assert set(picks(p)) == {"CALM"}                                   # clean one wins the slot
    p2 = build_plan(cands, 50000, per_sector=2)
    pk = picks(p2)
    assert pk["HOT"]["amount"] < pk["CALM"]["amount"]
    assert any("risen 93%" in t for t in pk["HOT"]["cautions"])


def test_too_expensive_pick_is_dropped_and_noted():
    cands = [c("BIG", score=90, price=60000.0), c("OK", score=80, price=100.0)]
    p = build_plan(cands, 50000, per_sector=2)
    assert set(picks(p)) == {"OK"}
    assert any("BIG" in n for n in p["notes"])


def test_sector_with_no_candidates_is_reported():
    p = build_plan([c("A", "IT")], 50000, sectors=["IT", "Pharma"])
    s = {x["sector"]: x for x in p["sectors"]}
    assert s["Pharma"]["picked"] == 0 and s["Pharma"]["note"]
    assert s["IT"]["picked"] == 1


def test_fewer_than_wanted_in_a_sector_is_not_forced():
    p = build_plan([c("A", "IT")], 50000, per_sector=2)
    assert len(p["picks"]) == 1 and p["sectors"][0]["note"]


def test_no_candidates_gives_empty_plan_with_reason():
    p = build_plan([], 50000)
    assert p["picks"] == [] and p["cash_left"] == 50000 and p["notes"]


def test_label_and_no_order_language():
    p = build_plan([c("A")], 50000)
    assert "not an order" in p["label"].lower() or "not investment advice" in p["label"].lower()

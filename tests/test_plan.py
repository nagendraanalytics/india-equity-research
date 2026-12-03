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


def test_price_trend_breaks_a_close_call_between_company_scores():
    cands = [c("A1", "IT", 80, price_long=30.0), c("A2", "IT", 78, price_long=85.0), c("A3", "IT", 60)]
    p = build_plan(cands, 50000, per_sector=1)
    assert set(picks(p)) == {"A2"}                       # 0.7*78+0.3*85 beats 0.7*80+0.3*30


def test_company_without_price_trend_ranks_on_its_own_score():
    cands = [c("A1", "IT", 80), c("A2", "IT", 70, price_long=100.0)]
    assert set(picks(build_plan(cands, 50000, per_sector=1))) == {"A1"}


def test_weak_price_trend_adds_a_caution():
    p = build_plan([c("A1", "IT", 90, price_long=25.0)], 50000)
    assert any("price trend" in x.lower() for x in picks(p)["A1"]["cautions"])
    q = build_plan([c("A1", "IT", 90, price_long=70.0)], 50000)
    assert not any("price trend" in x.lower() for x in picks(q)["A1"]["cautions"])


def test_a_plan_that_lands_in_one_sector_says_so_when_other_sectors_had_nobody():
    cands = [c("A1", "IT", 90), c("A2", "IT", 80), c("B1", "Pharma", 80, red_flags=["x"])]
    p = build_plan(cands, 50000, per_sector=2, sectors=["IT", "Pharma"])
    assert any("all in one sector" in n.lower() for n in p["notes"])


def test_a_spread_plan_has_no_concentration_note():
    cands = [c("A1", "IT", 90), c("B1", "Pharma", 85)]
    p = build_plan(cands, 50000, per_sector=1)
    assert not any("one sector" in n.lower() for n in p["notes"])


def test_a_sector_holding_over_half_the_invested_money_is_flagged():
    cands = [c("A1", "IT", 90), c("A2", "IT", 85), c("B1", "Pharma", 80)]
    p = build_plan(cands, 60000, per_sector=2)
    assert any("IT" in n and "of the money" in n for n in p["notes"])


def test_week_list_says_which_picks_are_ready_which_in_parts_and_which_wait():
    cands = [c("OK", "IT", 90, price_long=70), c("RAN", "Pharma", 85, near_high=True, return_1y=80.0, price_long=70),
             c("WEAK", "Auto", 80, price_long=20)]
    p = build_plan(cands, 60000, per_sector=1)
    week = {w["isin"]: w for w in p["week"]}
    assert week["OK"]["status"] == "ready"
    assert week["RAN"]["status"] == "in_parts"
    assert week["WEAK"]["status"] == "wait"
    assert all(w["text"] for w in week.values())
    words = " ".join(w["text"].lower() for w in week.values()).split()
    assert "buy" not in words and "sell" not in words


def checks(p):
    return {x["id"]: x for x in p["check"]["items"]}


def test_health_check_passes_on_a_balanced_plan():
    cands = [c("A1", "IT", 90), c("B1", "Pharma", 85), c("C1", "FMCG", 80)]
    p = build_plan(cands, 90000, per_sector=1)
    assert p["check"]["status"] == "pass"
    assert all(x["ok"] for x in p["check"]["items"])


def test_health_check_flags_one_sector_taking_most_of_the_money():
    cands = [c("A1", "IT", 90), c("A2", "IT", 85), c("A3", "IT", 80), c("B1", "Pharma", 70)]
    p = build_plan(cands, 100000, per_sector=3)
    assert p["check"]["status"] == "caution"
    assert not checks(p)["sector_spread"]["ok"]
    assert "IT" in checks(p)["sector_spread"]["text"]


def test_health_check_flags_mostly_medium_confidence_and_run_ups():
    cands = [c("M1", "IT", 90, confidence="medium"), c("M2", "Pharma", 85, confidence="medium"),
             c("H1", "FMCG", 80, return_1y=80.0, near_high=True)]
    p = build_plan(cands, 90000, per_sector=1)
    assert not checks(p)["evidence"]["ok"]
    assert checks(p)["run_ups"]["ok"]            # one run-up of three is not more than a third... exactly a third is fine


def test_health_check_flags_too_many_run_ups():
    cands = [c("H1", "IT", 90, return_1y=80.0, near_high=True), c("H2", "Pharma", 85, return_1y=70.0, near_high=True),
             c("OK", "FMCG", 80)]
    p = build_plan(cands, 90000, per_sector=1)
    assert not checks(p)["run_ups"]["ok"]


def test_health_check_with_no_picks_is_caution_and_never_blocks():
    p = build_plan([c("X", rating="hold")], 50000)
    assert p["check"]["status"] == "caution"
    assert not any(w in str(p["check"]).lower() for w in ("buy", "sell", "order"))

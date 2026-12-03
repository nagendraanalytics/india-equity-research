from datetime import date, timedelta

from starlette.testclient import TestClient

from ier.db.models import Fact, Instrument, Source
from tests.api.conftest import TODAY
from tests.api.test_api import FORBIDDEN, add_card, commit, world


def _prices(root, isin, closes):
    d = root / isin
    d.mkdir(parents=True)
    start = date.today() - timedelta(days=len(closes))
    rows = ["Date,Open,High,Low,Close,Volume"] + [
        f"{(start + timedelta(days=i)).isoformat()},{c},{c},{c},{c},1000" for i, c in enumerate(closes)]
    (d / f"prices__nse__{date.today().isoformat()}.csv").write_text("\n".join(rows), encoding="utf-8")


def _setup(factory, tmp_path, pledged=None):
    w = world(factory)
    def go(s):
        for key in ("a", "b", "c"):
            s.get(Instrument, w[key]).last_close = 100.0
        if pledged is not None:
            src = Source(url="u", type="filing", tier=1)
            s.add(src)
            s.flush()
            s.add(Fact(instrument_id=w["b"], source_id=src.id, metric="promoter_pledging", value=pledged,
                       period="FY26", period_end=date(2026, 3, 31)))
    commit(factory, go)
    add_card(factory, w["a"], 90, 70, rating="accumulate", run_date=date.today())
    add_card(factory, w["b"], 80, 70, rating="accumulate", run_date=date.today())
    add_card(factory, w["c"], 60, 50, rating="hold", run_date=date.today())
    _prices(tmp_path, w["isin_a"], [100 + i * 0.1 for i in range(300)])
    _prices(tmp_path, w["isin_b"], [100.0] * 300)
    return w


def test_plan_picks_accumulate_companies_and_splits_money(make_app, factory, tmp_path):
    w = _setup(factory, tmp_path)
    with TestClient(make_app(config={"local_dir": str(tmp_path)})) as c:
        body = c.get("/plan", params={"amount": 50000}).json()
    ids = {p["isin"] for p in body["picks"]}
    assert ids == {w["isin_a"], w["isin_b"]}              # the "hold" company is not picked
    assert body["invested"] + body["cash_left"] == 50000
    assert body["cash_reserved"] == 5000
    assert all(p["shares"] >= 1 and p["amount"] <= 22500 for p in body["picks"])


def test_plan_leaves_out_heavily_pledged_company(make_app, factory, tmp_path):
    w = _setup(factory, tmp_path, pledged=40.0)
    with TestClient(make_app(config={"local_dir": str(tmp_path)})) as c:
        body = c.get("/plan", params={"amount": 50000}).json()
    assert {p["isin"] for p in body["picks"]} == {w["isin_a"]}


def test_plan_allows_up_to_ten_companies_per_sector_and_no_more(make_app, factory, tmp_path):
    _setup(factory, tmp_path)
    with TestClient(make_app(config={"local_dir": str(tmp_path)})) as c:
        assert c.get("/plan", params={"amount": 50000, "per_sector": 10}).status_code == 200
        assert c.get("/plan", params={"amount": 50000, "per_sector": 11}).status_code == 422


def test_plan_validates_input_and_avoids_order_language(make_app, factory, tmp_path):
    _setup(factory, tmp_path)
    with TestClient(make_app(config={"local_dir": str(tmp_path)})) as c:
        assert c.get("/plan", params={"amount": 100}).status_code == 422
        assert c.get("/plan", params={"amount": 50000, "cash_pct": 90}).status_code == 422
        body = c.get("/plan", params={"amount": 50000}).json()
    body.pop("label")
    text = str(body).lower()
    assert not any(bad in text for bad in FORBIDDEN)


def _ohlc(root, isin, n):
    d = root / isin
    d.mkdir(parents=True, exist_ok=True)
    start = date.today() - timedelta(days=n)
    rows = ["Date,Open,High,Low,Close,Volume"] + [
        f"{(start + timedelta(days=i)).isoformat()},{100 + i},{103 + i},{98 + i},{101 + i},{1000 + i}" for i in range(n)]
    (d / f"prices__nse__{date.today().isoformat()}.csv").write_text("\n".join(rows), encoding="utf-8")


def test_candles_returns_the_last_days_of_open_high_low_close(make_app, factory, tmp_path):
    w = world(factory)
    _ohlc(tmp_path, w["isin_a"], 120)
    with TestClient(make_app(config={"local_dir": str(tmp_path)})) as c:
        body = c.get(f"/stocks/{w['isin_a']}/candles", params={"days": 22}).json()
        none = c.get(f"/stocks/{w['isin_b']}/candles").json()
        assert c.get(f"/stocks/{w['isin_a']}/candles", params={"days": 2}).status_code == 422
        assert c.get("/stocks/INE0000NOPE0/candles").status_code == 404
    assert body["status"] == "ok" and len(body["candles"]) == 22
    last = body["candles"][-1]
    assert last["open"] == 100 + 119 and last["high"] == 103 + 119 and last["low"] == 98 + 119 and last["close"] == 101 + 119
    assert body["candles"][0]["day"] < last["day"] and body["as_of"] == last["day"]
    assert none["status"] == "no_data" and none["candles"] == []
    text = str({k: v for k, v in body.items() if k != "label"}).lower()
    assert not any(bad in text for bad in FORBIDDEN)


def test_plan_includes_a_health_check_with_plain_items(make_app, factory, tmp_path):
    _setup(factory, tmp_path)
    r = TestClient(make_app()).get("/plan", params={"amount": 100000})
    assert r.status_code == 200
    chk = r.json()["check"]
    assert chk["status"] in ("pass", "caution")
    assert {i["id"] for i in chk["items"]} >= {"has_picks"}
    assert all(set(i) == {"id", "ok", "text"} for i in chk["items"])

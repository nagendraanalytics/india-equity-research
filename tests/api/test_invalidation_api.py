from datetime import date, timedelta

from starlette.testclient import TestClient

from ier.db.models import Fact, Source
from tests.api.test_api import FORBIDDEN, commit, world


def _prices(root, isin, closes):
    d = root / isin
    d.mkdir(parents=True)
    start = date.today() - timedelta(days=len(closes))
    rows = ["Date,Open,High,Low,Close,Volume"] + [
        f"{(start + timedelta(days=i)).isoformat()},{c},{c},{c},{c},1000" for i, c in enumerate(closes)]
    (d / f"prices__nse__{date.today().isoformat()}.csv").write_text("\n".join(rows), encoding="utf-8")


def _facts(factory, w, **metrics):
    def go(s):
        src = Source(url="http://example.test/f", type="filing", tier=1)
        s.add(src)
        s.flush()
        for m, v in metrics.items():
            s.add(Fact(instrument_id=w["a"], source_id=src.id, metric=m, value=v, period="FY26",
                       period_end=date(2026, 3, 31)))
    commit(factory, go)


def test_invalidation_gives_a_review_level_strengths_to_watch_and_red_flag_thresholds(make_app, factory, tmp_path):
    w = world(factory)
    _facts(factory, w, operating_margin=40.0)
    _prices(tmp_path, w["isin_a"], [100 + i * 0.5 for i in range(300)])          # steady rise
    with TestClient(make_app(config={"local_dir": str(tmp_path)})) as c:
        body = c.get(f"/stocks/{w['isin_a']}/invalidation").json()
        assert c.get("/stocks/INE0000NOPE0/invalidation").status_code == 404
    assert body["isin"] == w["isin_a"]
    assert body["price"]["status"] == "above" and body["price"]["review_level"]["value"] < body["price"]["close"]
    assert "closes below" in body["price"]["note"]
    om = next(x for x in body["long_term"] if x["metric"] == "operating_margin")
    assert om["turns_when"] == "falls below" and om["value"] == 40.0
    assert all("rule" in f and "triggered" in f for f in body["red_flags"])
    body.pop("label")          # the standing disclaimer says "not an order" on purpose
    text = str(body).lower()
    assert not any(bad in text for bad in FORBIDDEN)


def test_invalidation_without_a_price_file_still_answers_for_the_long_term(make_app, factory, tmp_path):
    w = world(factory)
    _facts(factory, w, operating_margin=40.0)
    with TestClient(make_app(config={"local_dir": str(tmp_path)})) as c:
        body = c.get(f"/stocks/{w['isin_a']}/invalidation").json()
    assert body["price"]["status"] == "no_data" and body["price"]["review_level"] is None
    assert body["long_term"]


def test_price_chart_has_close_and_both_averages_plus_volume(make_app, factory, tmp_path):
    w = world(factory)
    _prices(tmp_path, w["isin_a"], [100 + i * 0.5 for i in range(300)])
    with TestClient(make_app(config={"local_dir": str(tmp_path)})) as c:
        body = c.get(f"/stocks/{w['isin_a']}/chart?points=120").json()
        empty = c.get(f"/stocks/{w['isin_c']}/chart").json()
        assert c.get("/stocks/INE0000NOPE0/chart").status_code == 404
    assert len(body["dates"]) == 120
    price = body["panels"][0]
    assert price["kind"] == "price"
    assert [s["name"] for s in price["series"]] == ["Close", "50-day average", "200-day average"]
    assert all(len(s["values"]) == 120 for p in body["panels"] for s in p["series"])
    assert price["series"][2]["values"][-1] is not None           # 300 bars is enough for a 200-day average
    assert body["panels"][1]["kind"] == "bars"
    assert empty["panels"] == [] and "price" in empty["caption"]


def test_price_read_endpoint_gives_plain_lines(make_app, factory, tmp_path):
    w = world(factory)
    _prices(tmp_path, w["isin_a"], [100 + i * 0.5 for i in range(300)])
    with TestClient(make_app(config={"local_dir": str(tmp_path)})) as c:
        body = c.get(f"/stocks/{w['isin_a']}/price-read").json()
        none = c.get(f"/stocks/{w['isin_c']}/price-read").json()
        assert c.get("/stocks/INE0000NOPE0/price-read").status_code == 404
    assert body["status"] == "ok" and body["trend"]["state"] == "up" and body["lines"]
    assert none["status"] == "no_data" and none["lines"] == []

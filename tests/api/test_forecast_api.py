from datetime import date, timedelta

from starlette.testclient import TestClient

from ier.db.models import Instrument
from tests.api.test_api import FORBIDDEN, add_card, commit, world


def _prices(root, isin, closes):
    d = root / isin
    d.mkdir(parents=True)
    start = date.today() - timedelta(days=len(closes))
    rows = ["Date,Open,High,Low,Close,Volume"] + [
        f"{(start + timedelta(days=i)).isoformat()},{c},{c},{c},{c},1000" for i, c in enumerate(closes)]
    (d / f"prices__nse__{date.today().isoformat()}.csv").write_text("\n".join(rows), encoding="utf-8")


def test_forecast_lists_ranges_for_companies_with_prices_and_marks_the_rest(make_app, factory, tmp_path):
    w = world(factory)
    commit(factory, lambda s: s.get(Instrument, w["a"]).__setattr__("last_close", 100.0))
    add_card(factory, w["a"], 80, 70, rating="accumulate", run_date=date.today())
    _prices(tmp_path, w["isin_a"], [100 + (i % 7) - 3 + i * 0.05 for i in range(300)])
    with TestClient(make_app(config={"local_dir": str(tmp_path)})) as c:
        body = c.get("/forecast").json()
    assert "not a prediction" in body["label"]
    rows = {r["isin"]: r for r in body["items"]}
    a = rows[w["isin_a"]]
    assert a["status"] == "ok" and a["rating"] == "accumulate" and [x["days"] for x in a["ranges"]] == [5, 10, 20]
    assert any(r["status"] != "ok" for r in body["items"] if r["isin"] != w["isin_a"]) or len(rows) == 1
    keys = set()
    def walk(o):
        if isinstance(o, dict):
            keys.update(k.lower() for k in o)
            [walk(v) for v in o.values()]
        elif isinstance(o, list):
            [walk(v) for v in o]
    walk(body)
    assert keys.isdisjoint(FORBIDDEN)

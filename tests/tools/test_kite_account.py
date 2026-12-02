import pytest

from ier.tools import kite_account as ka
from ier.tools.zerodha import KiteError, KiteSessionExpired


class Resp:
    def __init__(self, body, status=200):
        self._b, self.status_code = body, status

    def json(self):
        return self._b


class Http:
    def __init__(self, routes):
        self.routes, self.calls = routes, []

    def get(self, url, headers=None, params=None):
        self.calls.append((url, headers))
        path = url.replace("https://api.kite.trade", "")
        return self.routes[path]

    def post(self, *a, **k):          # a read-only client must never post
        raise AssertionError("posted")


HOLD = {"status": "success", "data": [
    {"tradingsymbol": "INFY", "exchange": "NSE", "isin": "INE009A01021", "quantity": 10, "t1_quantity": 2,
     "average_price": 1500.0, "last_price": 1650.0, "pnl": 1500.0, "day_change_percentage": 1.2}]}
POS = {"status": "success", "data": {"net": [
    {"tradingsymbol": "TCS", "exchange": "NSE", "product": "CNC", "quantity": 5, "average_price": 3000.0,
     "last_price": 3100.0, "pnl": 500.0}], "day": []}}
ORD = {"status": "success", "data": [
    {"order_id": "1", "tradingsymbol": "INFY", "exchange": "NSE", "transaction_type": "BUY", "quantity": 10,
     "filled_quantity": 10, "price": 1500.0, "average_price": 1499.5, "status": "COMPLETE", "order_type": "LIMIT",
     "product": "CNC", "order_timestamp": "2026-12-02 10:15:00"}]}


def client(extra=None):
    routes = {"/portfolio/holdings": Resp(HOLD), "/portfolio/positions": Resp(POS), "/orders": Resp(ORD)}
    routes.update(extra or {})
    http = Http(routes)
    return ka.KiteAccount("key", "tok", http=http), http


def test_holdings_are_listed_with_plain_field_names():
    c, http = client()
    [h] = c.holdings()
    assert h == {"symbol": "INFY", "exchange": "NSE", "isin": "INE009A01021", "units": 12, "average_price": 1500.0,
                 "last_price": 1650.0, "value": 19800.0, "profit_loss": 1500.0, "day_change_pct": 1.2}
    assert http.calls[0][1]["Authorization"] == "token key:tok"


def test_open_positions_come_from_the_net_list():
    c, _ = client()
    [p] = c.positions()
    assert p["symbol"] == "TCS" and p["units"] == 5 and p["product"] == "CNC" and p["profit_loss"] == 500.0


def test_activity_lists_todays_requests_with_a_plain_side_word():
    c, _ = client()
    [a] = c.activity()
    assert a["symbol"] == "INFY" and a["side"] == "bought" and a["units"] == 10 and a["filled_units"] == 10
    assert a["status"] == "COMPLETE" and a["time"] == "2026-12-02 10:15:00" and a["id"] == "1"


def test_a_rejected_session_asks_for_a_new_login():
    c, _ = client({"/portfolio/holdings": Resp({"status": "error", "error_type": "TokenException", "message": "x"}, 403)})
    with pytest.raises(KiteSessionExpired):
        c.holdings()


def test_only_read_paths_can_be_called():
    c, _ = client()
    with pytest.raises(KiteError):
        c._get("/orders/regular")
    with pytest.raises(KiteError):
        c._get("/portfolio/positions/convert")

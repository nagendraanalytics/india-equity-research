"""Read-only view of one customer's Zerodha account: holdings, open positions and today's order activity.

Uses the customer's own Kite Connect app and the day's access token. Nothing here can place, change or
cancel anything: only the three GET paths below are allowed, and the client has no POST/PUT/DELETE.
"""
from __future__ import annotations

import re

import httpx

from ier.tools.zerodha import API, KiteError, _check

_ALLOWED = (re.compile(r"/portfolio/holdings"), re.compile(r"/portfolio/positions"), re.compile(r"/orders"))
_SIDE = {"BUY": "bought", "SELL": "sold"}


def _f(v) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


class KiteAccount:
    def __init__(self, api_key: str, access_token: str, *, http=None):
        self._headers = {"X-Kite-Version": "3", "Authorization": f"token {api_key}:{access_token}"}
        self._http = http or httpx.Client(timeout=30)

    def _get(self, path: str) -> list | dict:
        if not any(p.fullmatch(path) for p in _ALLOWED):
            raise KiteError(f"refused: {path} is not an allowed read-only path")
        return _check(self._http.get(API + path, headers=self._headers)).get("data") or []

    def holdings(self) -> list[dict]:
        out = []
        for r in self._get("/portfolio/holdings"):
            units = int(r.get("quantity") or 0) + int(r.get("t1_quantity") or 0)
            last = _f(r.get("last_price"))
            out.append({"symbol": r.get("tradingsymbol"), "exchange": r.get("exchange"), "isin": r.get("isin"),
                        "units": units, "average_price": _f(r.get("average_price")), "last_price": last,
                        "value": round(units * last, 2) if last is not None else None,
                        "profit_loss": _f(r.get("pnl")), "day_change_pct": _f(r.get("day_change_percentage"))})
        return out

    def positions(self) -> list[dict]:
        data = self._get("/portfolio/positions")
        rows = data.get("net", []) if isinstance(data, dict) else []
        return [{"symbol": r.get("tradingsymbol"), "exchange": r.get("exchange"), "product": r.get("product"),
                 "units": int(r.get("quantity") or 0), "average_price": _f(r.get("average_price")),
                 "last_price": _f(r.get("last_price")), "profit_loss": _f(r.get("pnl"))}
                for r in rows if int(r.get("quantity") or 0) != 0]

    def activity(self) -> list[dict]:
        return [{"id": r.get("order_id"), "symbol": r.get("tradingsymbol"), "exchange": r.get("exchange"),
                 "side": _SIDE.get(str(r.get("transaction_type")).upper(), "other"),
                 "units": int(r.get("quantity") or 0), "filled_units": int(r.get("filled_quantity") or 0),
                 "price": _f(r.get("price")), "average_price": _f(r.get("average_price")),
                 "status": r.get("status"), "kind": r.get("order_type"), "product": r.get("product"),
                 "time": r.get("order_timestamp")}
                for r in self._get("/orders")]

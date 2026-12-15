"""Thin Alpaca client. Paper trading only (checked on construction)."""
from __future__ import annotations

from datetime import date
from typing import Any, Dict, List, Optional

import httpx

from .config import assert_paper, Env


class AlpacaClient:
    def __init__(self, env: Env, client: Optional[httpx.Client] = None):
        assert_paper(env.alpaca_base_url)
        env.require_alpaca()
        self.base = env.alpaca_base_url.rstrip("/")
        self.data = env.alpaca_data_url.rstrip("/")
        self.http = client or httpx.Client(timeout=15.0)
        self.headers = {
            "APCA-API-KEY-ID": env.alpaca_key_id,
            "APCA-API-SECRET-KEY": env.alpaca_secret_key,
        }

    def _req(self, method: str, url: str, **kw) -> Any:
        r = self.http.request(method, url, headers=self.headers, **kw)
        r.raise_for_status()
        return r.json() if r.content else None

    def account(self) -> Dict[str, Any]:
        return self._req("GET", f"{self.base}/v2/account")

    def clock(self) -> Dict[str, Any]:
        return self._req("GET", f"{self.base}/v2/clock")

    def calendar(self, start: date, end: date) -> List[Dict[str, Any]]:
        return self._req("GET", f"{self.base}/v2/calendar",
                         params={"start": start.isoformat(), "end": end.isoformat()})

    def positions(self) -> List[Dict[str, Any]]:
        return self._req("GET", f"{self.base}/v2/positions")

    def open_orders(self) -> List[Dict[str, Any]]:
        return self._req("GET", f"{self.base}/v2/orders",
                         params={"status": "open", "limit": 500, "nested": "false"})

    def get_order_by_client_id(self, coid: str) -> Optional[Dict[str, Any]]:
        r = self.http.get(f"{self.base}/v2/orders:by_client_order_id",
                          headers=self.headers, params={"client_order_id": coid})
        if r.status_code == 404:
            return None
        r.raise_for_status()
        return r.json()

    def asset(self, symbol: str) -> Optional[Dict[str, Any]]:
        r = self.http.get(f"{self.base}/v2/assets/{symbol}", headers=self.headers)
        if r.status_code == 404:
            return None
        r.raise_for_status()
        return r.json()

    def last_price(self, symbol: str) -> float:
        j = self._req("GET", f"{self.data}/v2/stocks/{symbol}/trades/latest",
                      params={"feed": "iex"})
        return float(j["trade"]["p"])

    def submit_order(self, symbol: str, qty: int, side: str, client_order_id: str) -> Dict[str, Any]:
        if side not in ("buy", "sell"):
            raise ValueError(side)
        if qty < 1:
            raise ValueError("qty must be >= 1 (whole shares only; no short selling)")
        body = {"symbol": symbol, "qty": str(int(qty)), "side": side, "type": "market",
                "time_in_force": "day", "client_order_id": client_order_id}
        return self._req("POST", f"{self.base}/v2/orders", json=body)

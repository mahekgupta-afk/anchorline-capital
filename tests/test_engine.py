from datetime import date, datetime, timedelta, timezone

import httpx
import pytest

from app import engine, news as newsmod
from app.config import Env
from app.proposer import validate, build_prompt
from app.store import MemoryStore

TODAY = date(2026, 12, 15)
CAL = [{"date": (TODAY + timedelta(days=i)).isoformat()} for i in range(0, 5)]


class Broker:
    def __init__(self, open_=True, cash=100000.0):
        self.is_open, self.cash = open_, cash
        self.held, self.orders, self.fail_submit = {}, {}, False
        self.assets = {"ACME": {"tradable": True, "status": "active", "name": "Acme Robotics, Inc.", "exchange": "NASDAQ"},
                       "NOPE": {"tradable": False, "status": "active", "name": "Nope Corp", "exchange": "NYSE"},
                       "EDV": {"tradable": True, "status": "active", "name": "Vanguard World Funds Extended Duration ETF", "exchange": "ARCA"},
                       "OTCX": {"tradable": True, "status": "active", "name": "Acme Robotics OTC", "exchange": "OTC"}}

    def clock(self):
        return {"is_open": self.is_open, "timestamp": "2026-12-15T10:00:00-05:00"}
    def calendar(self, a, b): return CAL
    def account(self): return {"equity": "100000", "cash": str(self.cash)}
    def positions(self):
        return [{"symbol": s, "qty": str(q), "market_value": str(q * 100)} for s, q in self.held.items()]
    def open_orders(self): return [o for o in self.orders.values() if o["status"] == "new"]
    def asset(self, s): return self.assets.get(s)
    def last_price(self, s): return 100.0
    def get_order_by_client_id(self, c): return self.orders.get(c)
    def submit_order(self, symbol, qty, side, client_order_id):
        if self.fail_submit:
            raise RuntimeError("rejected")
        o = {"id": "x" + client_order_id, "symbol": symbol, "side": side, "qty": str(qty), "status": "filled",
             "filled_qty": str(qty), "filled_avg_price": "100.0", "client_order_id": client_order_id}
        self.orders[client_order_id] = o
        d = 1 if side == "buy" else -1
        self.held[symbol] = self.held.get(symbol, 0) + d * qty
        if self.held[symbol] == 0:
            del self.held[symbol]
        return o


def http_ok(status=200):
    return httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(status)))


def seed(store, ticker="ACME", conf=0.8, age_h=2, eid="alpaca:1"):
    store.save_news({"event_id": eid, "kind": "news", "source": "alpaca:benzinga", "url": "https://x.test/a",
                     "headline": "ACME wins contract", "summary": "", "symbols": [ticker],
                     "published_at": datetime.now(timezone.utc) - timedelta(hours=age_h)})
    store.add_proposal({"event_id": eid, "ticker": ticker, "action": "buy", "confidence": conf,
                        "reason": "Big contract", "source": "alpaca:benzinga"})


ENV = Env.load({})


def run(store, broker, http=None):
    store.save_settings(engine.get_settings(store))
    return engine.execute_queued(ENV, store, broker, http or http_ok(), engine.get_settings(store),
                                 TODAY, [date.fromisoformat(c["date"]) for c in CAL], True, "ok")


def test_buy_path_saves_reason_before_order_and_sizes_4_5pct():
    s, b = MemoryStore(), Broker()
    seed(s)
    run(s, b)
    pos = s.positions_by_status("pending")[0]
    assert pos["qty"] == 45 and pos["reason"] == "Big contract" and pos["url"] == "https://x.test/a"
    assert pos["exit_by"] == date(2026, 12, 17) and b.held == {"ACME": 45}
    assert s.queued_proposals() == []


def test_dead_link_blocks_order():
    s, b = MemoryStore(), Broker()
    seed(s)
    run(s, b, http_ok(404))
    assert b.orders == {} and s.proposals[1]["status"] == "rejected"


def test_untradable_blocks():
    s, b = MemoryStore(), Broker()
    seed(s, ticker="NOPE")
    run(s, b)
    assert b.orders == {}


def test_stale_news_expires():
    s, b = MemoryStore(), Broker()
    seed(s, age_h=100)
    run(s, b)
    assert b.orders == {} and s.proposals[1]["status"] == "expired"


def test_low_confidence_rejected():
    s, b = MemoryStore(), Broker()
    seed(s, conf=0.3)
    run(s, b)
    assert b.orders == {}


def test_repeat_event_not_traded_twice():
    s, b = MemoryStore(), Broker()
    seed(s)
    run(s, b)
    s.add_proposal({"event_id": "alpaca:1", "ticker": "ACME", "action": "buy", "confidence": 0.9,
                    "reason": "again", "source": "alpaca:benzinga"})
    run(s, b)
    assert len(b.orders) == 1


def test_failed_submit_leaves_no_phantom_position():
    s, b = MemoryStore(), Broker()
    b.fail_submit = True
    seed(s)
    run(s, b)
    assert s.positions == {} and any(i["kind"] == "buy_submit_failed" for i in s.incidents)


def test_daily_buy_limit():
    s, b = MemoryStore(), Broker()
    b.assets.update({f"T{i}": {"tradable": True, "status": "active", "name": "Acme Robotics", "exchange": "NYSE"} for i in range(8)})
    for i in range(8):
        seed(s, ticker=f"T{i}", eid=f"alpaca:{i}")
    run(s, b)
    assert len(b.orders) == 5


def test_reconcile_promotes_filled_and_closes_sold():
    s, b = MemoryStore(), Broker()
    seed(s)
    run(s, b)
    engine.reconcile_orders(s, b)
    pos = s.open_positions()[0]
    assert pos["entry_price"] == 100.0
    b.submit_order("ACME", 45, "sell", "exit-1-x")
    b.orders["exit-1-x"]["filled_avg_price"] = "103.0"
    s.update_position(pos["id"], exit_client_order_id="exit-1-x")
    engine.reconcile_orders(s, b)
    closed = s.positions[pos["id"]]
    assert closed["status"] == "closed" and round(closed["pnl"]) == 135


def test_cycle_sells_due_positions_even_if_ai_and_news_fail():
    s, b = MemoryStore(), Broker()
    b.held = {"ACME": 45}
    s.add_position({"ticker": "ACME", "qty": 45, "exit_by": TODAY, "event_id": "e", "status": "open",
                    "entry_price": 100.0, "entry_date": TODAY - timedelta(days=2)})

    class BoomLLM:
        def generate_json(self, *a, **k): raise RuntimeError("down")
    def boom(request): raise httpx.ConnectError("no net")
    rep = engine.run_cycle(ENV, s, b, httpx.Client(transport=httpx.MockTransport(boom)), BoomLLM())
    assert "ACME: sell submitted" in rep["exits"][0] and b.held == {}


# --- proposer validation / prompt-injection hygiene ---
ITEMS = [{"event_id": "a", "symbols": ["ACME"], "source": "s", "headline": "h", "summary": "",
          "published_at": datetime(2026, 12, 15, tzinfo=timezone.utc)}]


def test_validate_drops_unknown_ticker_item_and_bad_confidence():
    raw = {"decisions": [
        {"item_id": "a", "ticker": "EVIL", "action": "buy", "confidence": 0.9, "reason": "x"},
        {"item_id": "zzz", "ticker": "ACME", "action": "buy", "confidence": 0.9, "reason": "x"},
        {"item_id": "a", "ticker": "ACME", "action": "buy", "confidence": 7, "reason": "x"},
        {"item_id": "a", "ticker": "acme", "action": "buy", "confidence": 0.7, "reason": "ok"}]}
    out = validate(raw, ITEMS)
    assert [(d.ticker, d.confidence) for d in out] == [("ACME", 0.7)]
    assert validate({"decisions": "garbage"}, ITEMS) == [] and validate([], ITEMS) == []


def test_news_text_is_fenced_as_untrusted():
    p = build_prompt(ITEMS, [])
    assert "<<<h. >>>" in p and "allowed_tickers=ACME" in p


def test_nanosecond_timestamps_parse_on_py39():
    assert engine.ny_today({"timestamp": "2026-12-14T15:28:00.952905454-05:00"}) == date(2026, 12, 14)
    assert newsmod._dt("2026-12-14T20:02:11.123456789Z").year == 2026


def test_symbol_collision_with_unrelated_us_etf_is_blocked():
    s, b = MemoryStore(), Broker()
    s.save_news({"event_id": "alpaca:9", "kind": "news", "source": "alpaca:x", "url": "https://x.test/e",
                 "headline": "Endeavour Mining Announces 1.3 Moz Maiden Resource", "summary": "",
                 "symbols": ["EDV"], "published_at": datetime.now(timezone.utc) - timedelta(hours=1)})
    s.add_proposal({"event_id": "alpaca:9", "ticker": "EDV", "action": "buy", "confidence": 0.9, "reason": "x", "source": "alpaca:x"})
    run(s, b)
    assert b.orders == {} and "asset_matches_news" in s.proposals[1]["gate_detail"]


def test_otc_listing_blocked():
    s, b = MemoryStore(), Broker()
    seed(s, ticker="OTCX")
    run(s, b)
    assert b.orders == {} and "main_us_exchange" in s.proposals[1]["gate_detail"]


def test_asset_match_helper():
    from app.gate import asset_matches_news as m
    assert m("WM", "Waste Management, Inc.", "WM Announces Planned 9.3% Dividend Increase")
    assert m("NVS", "Novartis AG", "Novartis Receives FDA Approval")
    assert m("BABA", "Alibaba Group Holding Limited American Depositary Shares", "Alibaba's Qwen Model Integrated")
    assert not m("IGE", "iShares North American Natural Resources ETF", "Image Scan Holdings plc Announces Final Results")
    assert not m("EDV", "Vanguard World Funds Extended Duration ETF", "Endeavour Mining Announces Resource")


def test_symbol_without_market_data_is_rejected_not_retried_forever():
    import httpx
    s, b = MemoryStore(), Broker()
    seed(s, ticker="ACME")
    def no_price(sym):
        raise httpx.HTTPStatusError("404", request=httpx.Request("GET", "https://x"), response=httpx.Response(404))
    b.latest_price = no_price
    run(s, b)
    assert b.orders == {} and s.proposals[1]["status"] == "rejected"

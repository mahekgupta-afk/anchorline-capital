from datetime import date

import pytest

from app.calendar import exit_deadline
from app.config import Env, UnsafeConfig, assert_paper
from app.exits import run_exits, check_health, due_positions
from app.rules_config import RuleSettings, apply_changes
from app.store import MemoryStore

DAYS = [date(2026, 12, d) for d in (14, 15, 16, 17, 18)]


class FakeBroker:
    def __init__(self, held=None, is_open=True, open_orders=None, fail=()):
        self.held = held or {}
        self.is_open = is_open
        self._open = open_orders or []
        self.fail = set(fail)
        self.submitted = []

    def clock(self): return {"is_open": self.is_open}
    def positions(self): return [{"symbol": s, "qty": str(q)} for s, q in self.held.items()]
    def open_orders(self): return self._open

    def submit_order(self, symbol, qty, side, client_order_id):
        if symbol in self.fail:
            raise RuntimeError("boom")
        self.submitted.append((symbol, qty, side, client_order_id))
        return {"id": "o-" + client_order_id, "status": "accepted"}


def mkpos(store, t, qty, exit_by, ev):
    return store.add_position({"ticker": t, "qty": qty, "exit_by": exit_by, "event_id": ev})


# --- exit date maths ---
def test_buy_day_is_day_one():
    assert exit_deadline(date(2026, 12, 14), DAYS, 3, date(2026, 12, 18)) == date(2026, 12, 16)
    assert exit_deadline(date(2026, 12, 15), DAYS, 3, date(2026, 12, 18)) == date(2026, 12, 17)


def test_deadline_never_after_final_close():
    assert exit_deadline(date(2026, 12, 17), DAYS, 3, date(2026, 12, 18)) == date(2026, 12, 18)
    assert exit_deadline(date(2026, 12, 18), DAYS + [date(2026, 12, 21)], 3, date(2026, 12, 18)) == date(2026, 12, 18)


def test_weekend_skipped():
    days = [date(2026, 12, 17), date(2026, 12, 18), date(2026, 12, 21), date(2026, 12, 22)]
    assert exit_deadline(date(2026, 12, 17), days, 3, date(2027, 1, 1)) == date(2026, 12, 21)


# --- timed sells ---
def test_due_position_is_sold_without_ai():
    s, b = MemoryStore(), FakeBroker(held={"ACME": 45})
    mkpos(s, "ACME", 45, date(2026, 12, 16), "e1")
    out = run_exits(s, b, date(2026, 12, 16), date(2026, 12, 18))
    assert b.submitted == [("ACME", 45, "sell", "exit-1-2026-12-16")]
    assert "submitted" in out[0]


def test_not_yet_due_is_kept():
    s, b = MemoryStore(), FakeBroker(held={"ACME": 45})
    mkpos(s, "ACME", 45, date(2026, 12, 17), "e1")
    run_exits(s, b, date(2026, 12, 16), date(2026, 12, 18))
    assert b.submitted == []


def test_overdue_is_sold_immediately():
    s, b = MemoryStore(), FakeBroker(held={"ACME": 45})
    mkpos(s, "ACME", 45, date(2026, 12, 15), "e1")
    run_exits(s, b, date(2026, 12, 17), date(2026, 12, 18))
    assert len(b.submitted) == 1


def test_final_day_closes_everything():
    s, b = MemoryStore(), FakeBroker(held={"A": 1, "B": 2})
    mkpos(s, "A", 1, date(2026, 12, 18), "e1")
    mkpos(s, "B", 2, date(2026, 12, 21), "e2")
    run_exits(s, b, date(2026, 12, 18), date(2026, 12, 18))
    assert {x[0] for x in b.submitted} == {"A", "B"}


def test_market_closed_defers():
    s, b = MemoryStore(), FakeBroker(held={"A": 1}, is_open=False)
    mkpos(s, "A", 1, date(2026, 12, 15), "e1")
    assert run_exits(s, b, date(2026, 12, 16), date(2026, 12, 18)) == ["market closed: exits deferred"]
    assert b.submitted == []


def test_no_double_sell_when_sell_already_working():
    s = MemoryStore()
    b = FakeBroker(held={"A": 1}, open_orders=[{"symbol": "A", "side": "sell"}])
    mkpos(s, "A", 1, date(2026, 12, 15), "e1")
    run_exits(s, b, date(2026, 12, 16), date(2026, 12, 18))
    assert b.submitted == []


def test_one_failure_does_not_stop_other_exits():
    s, b = MemoryStore(), FakeBroker(held={"A": 1, "B": 2}, fail=["A"])
    mkpos(s, "A", 1, date(2026, 12, 15), "e1")
    mkpos(s, "B", 2, date(2026, 12, 15), "e2")
    run_exits(s, b, date(2026, 12, 16), date(2026, 12, 18))
    assert [x[0] for x in b.submitted] == ["B"]
    assert any(i["kind"] == "exit_failed" for i in s.incidents)


def test_sells_whatever_alpaca_holds_not_stale_qty():
    s, b = MemoryStore(), FakeBroker(held={"A": 40})
    mkpos(s, "A", 45, date(2026, 12, 15), "e1")
    run_exits(s, b, date(2026, 12, 16), date(2026, 12, 18))
    assert b.submitted[0][1] == 40


# --- health ---
def test_health_ok_and_mismatch():
    s, b = MemoryStore(), FakeBroker(held={"A": 10})
    mkpos(s, "A", 10, date(2026, 12, 17), "e1")
    assert check_health(s, b)[0]
    b.held = {"A": 10, "ZZZ": 5}
    ok, detail = check_health(s, b)
    assert not ok and "ZZZ" in detail


# --- paper-only guard ---
@pytest.mark.parametrize("url", ["https://api.alpaca.markets", "http://paper-api.alpaca.markets",
                                 "https://paper-api.alpaca.markets.evil.com", ""])
def test_refuses_non_paper_url(url):
    with pytest.raises(UnsafeConfig):
        assert_paper(url)
    with pytest.raises(UnsafeConfig):
        Env.load({"ALPACA_BASE_URL": url})


def test_accepts_paper_url():
    assert Env.load({"ALPACA_BASE_URL": "https://paper-api.alpaca.markets/"}).alpaca_base_url.endswith("alpaca.markets")


# --- settings safety bounds ---
def test_settings_cannot_loosen_hard_limits():
    s = RuleSettings()
    for bad in ({"max_position_pct": 0.9}, {"max_hold_trading_days": 30}, {"buy_cap_pct": 0.2},{"max_buys_per_day": 99},
                {"nope": 1}):
        with pytest.raises(ValueError):
            apply_changes(s, bad)
    assert apply_changes(s, {"max_hold_trading_days": 2}).version == 2

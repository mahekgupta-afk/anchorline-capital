from datetime import date
from app.learning import learn_from_close
from app.store import MemoryStore


def pos(s, src="alpaca:x", entry=100.0, qty=10):
    return s.add_position({"ticker": "ACME", "qty": qty, "entry_price": entry, "exit_by": date(2026, 12, 17),
                           "event_id": f"e{len(s.positions)}", "source": src, "url": "https://x.test", "headline": "h",
                           "reason": "r", "status": "open"})["id"]


def P(s, i): return dict(s.positions[i], id=i)


def test_win_raises_loss_lowers_and_is_logged_once():
    s = MemoryStore(); i = pos(s)
    r = learn_from_close(s, P(s, i), 20.0)          # +2% -> +0.08
    assert abs(r["new"] - 1.08) < 1e-9 and s.get_trust("alpaca:x") == 1.08
    assert learn_from_close(s, P(s, i), 20.0) is None   # same trade never counted twice
    j = pos(s); learn_from_close(s, P(s, j), -100.0)    # -10% -> capped -0.10
    assert abs(s.get_trust("alpaca:x") - 0.98) < 1e-9 and len(s.trust_log()) == 2


def test_bounds_hold():
    s = MemoryStore(); s.set_trust("a", 1.49); i = pos(s, "a"); learn_from_close(s, P(s, i), 500.0)
    assert s.get_trust("a") == 1.5
    s.set_trust("b", 0.21); j = pos(s, "b"); learn_from_close(s, P(s, j), -500.0)
    assert s.get_trust("b") == 0.2


def test_no_learning_without_pnl_or_source():
    s = MemoryStore(); i = pos(s)
    assert learn_from_close(s, P(s, i), None) is None
    k = pos(s, src=None); assert learn_from_close(s, P(s, k), 50.0) is None
    assert s.trust == {}

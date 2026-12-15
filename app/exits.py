"""Timed exits and health checks. Depends only on broker + store: no AI, news or email.

Sells for the exit date must run even if everything else is down.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Dict, List

from .gate import GateContext, trim_orders


def due_positions(open_positions: List[Dict[str, Any]], today: date, final_close: date) -> List[Dict[str, Any]]:
    """Positions that must be sold now: exit_by reached/overdue, or the final day."""
    out = []
    for p in open_positions:
        exit_by = p["exit_by"] if isinstance(p["exit_by"], date) else date.fromisoformat(str(p["exit_by"])[:10])
        if exit_by <= today or today >= final_close:
            out.append(p)
    return out


def run_exits(store, broker, today: date, final_close: date) -> List[str]:
    """Submit market sells for everything due. Idempotent per position per day.

    Returns a list of human-readable actions. Never raises for one failing
    position: the others still go out, and the failure is logged as an incident.
    """
    actions: List[str] = []
    if not broker.clock()["is_open"]:
        return ["market closed: exits deferred"]
    held = {p["symbol"]: p for p in broker.positions()}
    open_sells = {o["symbol"] for o in broker.open_orders() if o["side"] == "sell"}
    for pos in due_positions(store.open_positions(), today, final_close):
        t = pos["ticker"]
        try:
            if t in open_sells:
                actions.append(f"{t}: sell already working")
                continue
            hp = held.get(t)
            if hp is None or float(hp["qty"]) <= 0:
                store.close_position(pos["id"], closed_at=datetime.utcnow(), pnl=None)
                store.log_incident("position_missing", f"{t} not held at Alpaca; marked closed")
                actions.append(f"{t}: not held, marked closed")
                continue
            coid = f"exit-{pos['id']}-{today.isoformat()}"
            o = broker.submit_order(t, int(float(hp["qty"])), "sell", coid)
            store.update_position(pos["id"], exit_client_order_id=coid)
            store.log_trade({"position_id": pos["id"], "side": "sell", "ticker": t,
                             "qty": int(float(hp["qty"])), "client_order_id": coid,
                             "alpaca_order_id": o.get("id"), "status": o.get("status"),
                             "detail": f"timed exit (exit_by {pos['exit_by']})"})
            actions.append(f"{t}: sell submitted ({coid})")
        except Exception as e:  # keep going for the other positions
            store.log_incident("exit_failed", f"{t}: {e!r}")
            actions.append(f"{t}: EXIT FAILED {e!r}")
    return actions


def run_trims(store, broker, ctx: GateContext, today: date) -> List[str]:
    out = []
    for t, shares in trim_orders(ctx):
        coid = f"trim-{t}-{today.isoformat()}"
        try:
            o = broker.submit_order(t, shares, "sell", coid)
            store.log_trade({"position_id": None, "side": "sell", "ticker": t, "qty": shares,
                             "client_order_id": coid, "alpaca_order_id": o.get("id"),
                             "status": o.get("status"), "detail": "trim above 10% limit"})
            out.append(f"{t}: trimmed {shares}")
        except Exception as e:
            store.log_incident("trim_failed", f"{t}: {e!r}")
            out.append(f"{t}: TRIM FAILED {e!r}")
    return out


def check_health(store, broker) -> tuple:
    """Run health: local open positions must match Alpaca's. Returns (ok, detail)."""
    mine = {}
    for p in store.open_positions():
        mine[p["ticker"]] = mine.get(p["ticker"], 0) + float(p["qty"])
    theirs = {p["symbol"]: float(p["qty"]) for p in broker.positions()}
    problems = []
    for t in sorted(set(mine) | set(theirs)):
        if abs(mine.get(t, 0) - theirs.get(t, 0)) > 1e-6:
            problems.append(f"{t}: ours {mine.get(t,0):g} vs Alpaca {theirs.get(t,0):g}")
    if problems:
        return False, "; ".join(problems)
    return True, "state matches Alpaca"

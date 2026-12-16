"""One trading cycle. Order matters: exits and reconciliation never depend on AI, news or email."""
from __future__ import annotations

import logging
import re
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from .learning import learn_from_close
from . import news as newsmod
from .calendar import exit_deadline
from .exits import check_health, run_exits, run_trims
from .gate import GateContext, PendingOrder, Position, Proposal, evaluate_buy
from .proposer import propose
from .rules_config import RuleSettings, validate

log = logging.getLogger("anchorline")
NY = ZoneInfo("America/New_York")
TRANSIENT = {"market_open", "run_health", "rules_current", "buys_not_paused"}  # keep queued
FATAL_BROKER_STATES = {"canceled", "expired", "rejected", "done_for_day"}


def _d(x) -> date:
    return x if isinstance(x, date) else date.fromisoformat(str(x)[:10])


def ny_today(clock: Dict[str, Any]) -> date:
    ts = re.sub(r"(\.\d{6})\d+", r"\1", clock["timestamp"].replace("Z", "+00:00"))  # py3.9 max 6 digits
    return datetime.fromisoformat(ts).astimezone(NY).date()


def get_settings(store) -> RuleSettings:
    s = store.latest_settings()
    if s is None:
        s = validate(RuleSettings())
        store.save_settings(s)
    return s


def reconcile_orders(store, broker) -> List[str]:
    """Promote filled buys to open; cancel unfilled ones; close positions whose sell filled."""
    out = []
    for p in store.positions_by_status("pending"):
        o = broker.get_order_by_client_id(p["buy_client_order_id"])
        if o is None:
            continue
        filled = float(o.get("filled_qty") or 0)
        if o["status"] == "filled" or (o["status"] in FATAL_BROKER_STATES and filled > 0):
            store.update_position(p["id"], status="open", qty=filled,
                                  entry_price=float(o["filled_avg_price"]))
            out.append(f"{p['ticker']}: buy filled {filled:g} @ {o['filled_avg_price']}")
        elif o["status"] in FATAL_BROKER_STATES:
            store.update_position(p["id"], status="cancelled")
            out.append(f"{p['ticker']}: buy {o['status']} unfilled")
    for p in store.positions_by_status("open"):
        coid = p.get("exit_client_order_id")
        if not coid:
            continue
        o = broker.get_order_by_client_id(coid)
        if o and o["status"] == "filled":
            px = float(o["filled_avg_price"])
            qty = float(o["filled_qty"])
            pnl = (px - float(p["entry_price"] or px)) * qty
            store.close_position(p["id"], exit_price=px, pnl=pnl, closed_at=datetime.now(timezone.utc))
            out.append(f"{p['ticker']}: sold @ {px} pnl {pnl:+.2f}")
            try:
                ch = learn_from_close(store, p, pnl)
                if ch:
                    out.append(f"trust {ch['source']}: {ch['old']:.2f} -> {ch['new']:.2f} ({ch['note']})")
            except Exception as e:
                store.log_incident("learning_failed", f"{type(e).__name__}: {str(e)[:120]}")
    return out


def ingest_and_propose(env, store, http, llm, settings: RuleSettings) -> Dict[str, int]:
    stats = newsmod.collect(env, http, settings.max_event_age_hours, store)
    items = store.news_by_status("new")
    if not items:
        return dict(stats, proposed=0)
    macro = store.macro_items()
    batch = sorted(items, key=lambda n: n["published_at"], reverse=True)[:12]
    decisions = propose(llm, store, batch, macro)
    by_id = {i["event_id"]: i for i in batch}
    n_buy = 0
    for d in decisions:
        it = by_id[d.item_id]
        if d.action == "buy":
            store.add_proposal({"event_id": f"{d.item_id}", "ticker": d.ticker, "action": "buy",
                                "confidence": d.confidence, "reason": d.reason, "source": it["source"]})
            n_buy += 1
    for i in batch:           # every item in the batch is now judged (buy -> proposal, else skipped)
        store.set_news_status(i["event_id"], "done")
    return dict(stats, proposed=n_buy)


def _pending_orders(broker, price_of) -> List[PendingOrder]:
    out = []
    for o in broker.open_orders():
        if o["side"] != "buy":
            continue
        q = float(o.get("qty") or 0)
        notional = float(o["notional"]) if o.get("notional") else q * price_of(o["symbol"])
        out.append(PendingOrder(o["symbol"], "buy", notional))
    return out


def execute_queued(env, store, broker, http, settings, today: date, trading_days, healthy, health_detail) -> List[str]:
    log_out: List[str] = []
    queued = store.queued_proposals()
    if not queued:
        return log_out
    clock = broker.clock()
    acct = broker.account()
    prices: Dict[str, float] = {}

    def price_of(sym):
        if sym not in prices:
            prices[sym] = broker.last_price(sym)
        return prices[sym]

    news_by_id = {n["event_id"]: n for n in (store.news.values() if hasattr(store, "news") else [])} \
        if not hasattr(store, "conn") else None
    traded = store.traded_event_ids()
    bought_today = sum(1 for p in store.positions_by_status("open") + store.positions_by_status("pending")
                       if _d(p["entry_date"]) == today)
    # best score first
    for pr in sorted(queued, key=lambda p: -float(p["confidence"]) * store.get_trust(p["source"])):
        item = _news_item(store, pr["event_id"], news_by_id)
        if item is None:
            store.update_proposal(pr["id"], status="rejected", gate_detail="news item missing")
            continue
        event_key = f"{pr['event_id']}:{pr['ticker']}"
        try:
            px = price_of(pr["ticker"])
            asset = broker.asset(pr["ticker"])
            tradable = bool(asset and asset.get("tradable") and asset.get("status") == "active")
            link_ok = newsmod.link_works(http, item["url"])
            exit_by = exit_deadline(today, trading_days, settings.max_hold_trading_days, settings.final_close_date)
        except Exception as e:
            resp = getattr(e, "response", None)
            if resp is not None and getattr(resp, "status_code", 0) == 404:   # no such symbol / no price: permanent
                store.update_proposal(pr["id"], status="rejected", gate_detail="no market data for this symbol (404)")
                continue
            store.log_incident("execute_prep_failed", f"{pr['ticker']}: {type(e).__name__}: {str(e)[:120]}")
            continue
        positions = {p["symbol"]: Position(p["symbol"], float(p["qty"]), float(p["market_value"]))
                     for p in broker.positions()}
        ctx = GateContext(now=datetime.now(timezone.utc), equity=float(acct["equity"]), cash=float(acct["cash"]),
                          positions=positions, pending_orders=_pending_orders(broker, price_of),
                          tradable=tradable, asset_name=(asset or {}).get("name", ""),
                          exchange=(asset or {}).get("exchange", ""), market_open=bool(clock["is_open"]), link_ok=link_ok,
                          traded_event_ids=traded, reason_saved=bool(pr["reason"].strip()),
                          exit_date=exit_by, today=today, healthy=healthy, health_detail=health_detail,
                          settings=settings, settings_current=True)
        p = Proposal(ticker=pr["ticker"], event_id=event_key, source=pr["source"], url=item["url"],
                     headline=item["headline"], event_time=item["published_at"], reason=pr["reason"],
                     confidence=float(pr["confidence"]), source_trust=store.get_trust(pr["source"]), price=px,
                     summary=item.get("summary") or "")
        res = evaluate_buy(p, ctx)
        if bought_today >= settings.max_buys_per_day and res.allowed:
            res.allowed = False
            res.checks.append(type(res.checks[0])("daily_buy_limit", False, f"{settings.max_buys_per_day}/day"))
        if not res.allowed:
            names = {c.name for c in res.failures}
            if names <= TRANSIENT:
                continue                                   # try again next cycle
            status = "expired" if "news_recent" in names else "rejected"
            store.update_proposal(pr["id"], status=status, gate_detail=res.explain()[:500])
            log_out.append(f"{pr['ticker']}: {res.explain()}")
            continue
        coid = "buy-" + newsmod.make_id("b", event_key)[2:] 
        pos = store.add_position({"ticker": pr["ticker"], "qty": res.qty, "entry_date": today, "exit_by": exit_by,
                                  "event_id": event_key, "source": pr["source"], "url": item["url"],
                                  "headline": item["headline"], "reason": pr["reason"],
                                  "confidence": float(pr["confidence"]),
                                  "source_trust": store.get_trust(pr["source"]),
                                  "buy_client_order_id": coid, "status": "pending"})   # saved BEFORE the order
        try:
            o = broker.submit_order(pr["ticker"], res.qty, "buy", coid)
        except Exception as e:
            store.delete_position(pos["id"])
            store.log_incident("buy_submit_failed", f"{pr['ticker']}: {type(e).__name__}: {str(e)[:150]}")
            store.update_proposal(pr["id"], status="rejected", gate_detail=f"order failed: {type(e).__name__}")
            continue
        store.log_trade({"position_id": pos["id"], "side": "buy", "ticker": pr["ticker"], "qty": res.qty,
                         "client_order_id": coid, "alpaca_order_id": o.get("id"), "status": o.get("status"),
                         "detail": pr["reason"][:300]})
        store.update_proposal(pr["id"], status="executed", gate_detail=res.explain())
        traded.add(event_key)
        bought_today += 1
        log_out.append(f"{pr['ticker']}: BUY {res.qty} (exit by {exit_by}) - {pr['reason'][:80]}")
    return log_out


def _news_item(store, event_id, cache):
    if cache is not None:
        return cache.get(event_id)
    r = store._q("select * from news_events where event_id=%s", [event_id]).fetchone()
    return r


def run_cycle(env, store, broker, http, llm: Optional[Any]) -> Dict[str, Any]:
    rep: Dict[str, Any] = {"at": datetime.now(timezone.utc).isoformat()}
    clock = broker.clock()
    today = ny_today(clock)
    settings = get_settings(store)
    cal = [date.fromisoformat(c["date"]) for c in broker.calendar(today, today + timedelta(days=21))]
    # 1. Safety first: exits, reconciliation, trims. No AI, news or email involved.
    try:
        rep["exits"] = run_exits(store, broker, today, settings.final_close_date)
        rep["reconcile"] = reconcile_orders(store, broker)
    except Exception as e:
        store.log_incident("safety_step_failed", f"{type(e).__name__}: {str(e)[:150]}")
        rep["safety_error"] = str(e)[:100]
    try:
        a = broker.account()
        store.save_snapshot(float(a["equity"]), float(a["cash"]))
    except Exception as e:
        store.log_incident("snapshot_failed", f"{type(e).__name__}: {str(e)[:100]}")
    healthy, detail = check_health(store, broker)
    rep["healthy"] = healthy
    if not healthy:
        store.log_incident("unhealthy", detail[:300])
    # 1b. Rule-change email from the verified sender (never blocks safety steps)
    try:
        if env.gmail_address and llm is not None:
            from .mailer import send_email
            from .rulemail import process_inbox
            rep["mail"] = process_inbox(env, store, llm, send_email if env.mail_send else None)
            settings = get_settings(store)            # pick up any accepted change at once
        else:
            rep["mail"] = "mail or AI not configured"
    except Exception as e:
        store.log_incident("mail_failed", f"{type(e).__name__}: {str(e)[:150]}")
        rep["mail"] = f"failed: {type(e).__name__}"
    # 2. Intake + AI (may fail; never blocks the above)
    try:
        if llm is None:
            rep["intake"] = "AI not configured"
        else:
            rep["intake"] = ingest_and_propose(env, store, http, llm, settings)
    except Exception as e:
        msg = f"{type(e).__name__}: {str(e)[:150]}"
        if "cap reached" in msg and any(i.get("kind") == "intake_or_ai_failed" and "cap reached" in (i.get("detail") or "")
                                        and i.get("created_at") is not None
                                        and i["created_at"].date() == datetime.now(timezone.utc).date()
                                        for i in store.incidents_since(datetime.now(timezone.utc) - timedelta(hours=24))):
            rep["intake"] = "AI daily call cap reached (already logged today)"
        else:
            store.log_incident("intake_or_ai_failed", msg)
        rep["intake"] = f"failed: {type(e).__name__}"
    # 3. Orders, only through the gate (and only while the market is open)
    try:
        rep["orders"] = "market closed: nothing queued is sent" if not clock["is_open"] else execute_queued(env, store, broker, http, settings, today, cal, healthy, detail)
    except Exception as e:
        store.log_incident("execute_failed", f"{type(e).__name__}: {str(e)[:150]}")
        rep["orders"] = f"failed: {type(e).__name__}"
    # 4. Daily report before the US open (a failure here never affects trading)
    try:
        if env.gmail_address and not env.mail_send:
            rep["report"] = "sent by the external job (MAIL_SEND off here)"
        elif env.gmail_address:
            from .report import send_if_due
            rep["report"] = send_if_due(env, store, broker)
    except Exception as e:
        store.log_incident("report_failed", f"{type(e).__name__}: {str(e)[:150]}")
        rep["report"] = f"failed: {type(e).__name__}"
    return rep


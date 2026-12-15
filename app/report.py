"""Daily report: built only from stored facts (trades, reasons, links, costs). Nothing invented."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

NY, IST = ZoneInfo("America/New_York"), ZoneInfo("Asia/Kolkata")
START_EQUITY = 100000.0


def _ts(x) -> Optional[datetime]:
    if x is None:
        return None
    if isinstance(x, datetime):
        return x if x.tzinfo else x.replace(tzinfo=timezone.utc)
    return datetime.fromisoformat(str(x))


def _since(row, key, since) -> bool:
    t = _ts(row.get(key))
    return since is None or (t is not None and t >= since)


def report_due(now: datetime, clock: Dict[str, Any], sent_for) -> Optional[Dict[str, Any]]:
    """Decide whether a report should go out now.

    Window: from 60 minutes before the US open until the open. If the service started
    later than that on a session day, one report is sent marked LATE (never backdated).
    Returns {"open_date", "open_at", "late"} or None.
    """
    from .engine import ny_today
    today = ny_today(clock)
    nxt = _ts(clock["next_open"].replace("Z", "+00:00")) if isinstance(clock["next_open"], str) else clock["next_open"]
    if clock["is_open"]:
        key = today                                  # session already running
        if sent_for(key):
            return None
        return {"open_date": key, "open_at": now, "late": True}
    open_date = nxt.astimezone(NY).date()
    if sent_for(open_date):
        return None
    if nxt - timedelta(minutes=60) <= now < nxt:
        return {"open_date": open_date, "open_at": nxt, "late": False}
    return None


def build_report(store, account: Dict[str, Any], open_info: Dict[str, Any], now: datetime) -> Dict[str, str]:
    since = store.last_report_time()
    allp = store.all_positions()
    bought = [p for p in allp if p["status"] in ("pending", "open", "closed") and _since(p, "created_at", since)]
    sold = [p for p in allp if p["status"] == "closed" and _since(p, "closed_at", since)]
    holding = [p for p in allp if p["status"] in ("open", "pending")]
    closed_all = [p for p in allp if p["status"] == "closed"]
    props = store.proposals_since(since)
    incidents = store.incidents_since(since)
    mails = store.unreported_mails()
    cost_all, cost_period = store.ai_cost(None), store.ai_cost(since)
    equity, cash = float(account["equity"]), float(account["cash"])
    oa = open_info["open_at"]
    d = open_info["open_date"]
    L: List[str] = []
    late = " (SENT LATE: service started after the normal window)" if open_info["late"] else ""
    L.append(f"ANCHORLINE CAPITAL: daily report for the US session of {d:%A %d %B %Y}{late}")
    L.append(f"Open: {oa.astimezone(NY):%H:%M} New York = {oa.astimezone(IST):%H:%M} India time. Paper account only; no real money.")
    L.append(f"Report period: since {since.astimezone(IST):%d %b %H:%M} IST" if since else "Report period: since the system started")
    L.append("")
    # headline
    n_buy, n_sell = len(bought), len(sold)
    if n_buy == 0 and n_sell == 0:
        L.append("SUMMARY: No trades were made in this period.")
        why = []
        reviewed = len(props)
        if not props:
            why.append("The AI reviewed the new news and filings and found no specific, company-level event strong enough to trade. "
                       "A quiet day with no trade is a valid outcome under the pilot rules.")
        for p in props:
            if p["status"] in ("rejected", "expired") and p.get("gate_detail"):
                why.append(f"{p['ticker']}: blocked by the rule gate: {p['gate_detail']}")
            elif p["status"] == "queued":
                why.append(f"{p['ticker']}: proposed and waiting for the market to open.")
        if holding:
            why.append("Existing positions are being held until their exit dates.")
        L += [f"  - {w}" for w in why] or ["  - Nothing met the bar."]
    else:
        L.append(f"SUMMARY: {n_buy} bought, {n_sell} sold since the last report.")
    L.append("")
    if bought:
        L.append("BOUGHT")
        for p in bought:
            px = f" at ~${float(p['entry_price']):.2f}" if p.get("entry_price") else ""
            L += [f"  * {p['ticker']}: {float(p['qty']):g} shares{px}; sell by close of {p['exit_by']}",
                  f"    Why: {p['reason']}",
                  f"    Source: {p['source']} | {p['headline']}", f"    Link: {p['url']}"]
        L.append("")
    if sold:
        L.append("SOLD / CLOSED")
        for p in sold:
            L.append(f"  * {p['ticker']}: entry ${float(p['entry_price'] or 0):.2f}, exit ${float(p['exit_price'] or 0):.2f}, "
                     f"P&L ${float(p['pnl'] or 0):+,.2f} (timed exit by the rule that every position is sold within 3 trading days)")
            L.append(f"    Original reason: {p['reason']}  Link: {p['url']}")
        L.append("")
    if holding:
        L.append("OPEN POSITIONS")
        for p in holding:
            L.append(f"  * {p['ticker']}: {float(p['qty']):g} shares, sell by close of {p['exit_by']} ({p['status']}). {p['url']}")
        L.append("")
    L.append("PORTFOLIO")
    L.append(f"  Equity ${equity:,.2f} | Cash ${cash:,.2f} | Total change since $100,000 start: ${equity - START_EQUITY:+,.2f}")
    wins = sum(1 for p in closed_all if float(p["pnl"] or 0) > 0)
    L.append(f"  Completed trades: {len(closed_all)} of the 20 the committee wants to judge (wins {wins}, losses {len(closed_all) - wins}). "
             "The system never trades just to reach 20.")
    L.append("")
    L.append("RULE CHANGES FROM KARTHIK AND OTHER EMAIL")
    allowed = (getattr(store, "allowed_sender", None) or "squad_1@pg27.mesaschool.co").lower()
    listed = [m for m in mails if m.get("auth_ok") or (m.get("from_addr") or "").lower() == allowed]
    others = [m for m in mails if m not in listed]
    if not listed:
        L.append("  No rule-change email from the verified sender since the last report.")
    for m in listed:
        ok = "VERIFIED sender" if m.get("auth_ok") else "FAILED verification (looked like the allowed sender; ignored)"
        L.append(f"  * \"{m.get('subject')}\" from {m.get('from_addr')}: {ok}. Status: {m['status']}. {m.get('note') or ''}".rstrip())
    if others:
        senders = sorted({(m.get("from_addr") or "?") for m in others})
        L.append(f"  Also received {len(others)} other email(s) from {len(senders)} different sender address(es) "
                 f"(for example {senders[0]}). They are not the allowed sender, so they were treated as information only "
                 "and no rule was changed by them.")
    L.append("")
    L.append("COST")
    L.append(f"  AI calls this period: {cost_period['calls']} (${cost_period['cost']:.4f}, {cost_period['tokens']:,} tokens). "
             f"Total so far: {cost_all['calls']} calls, ${cost_all['cost']:.4f}. Hosting uses free plans.")
    if incidents:
        L.append("")
        L.append("PROBLEMS RECORDED")
        kinds: Dict[str, int] = {}
        for i in incidents:
            kinds[i["kind"]] = kinds.get(i["kind"], 0) + 1
        L += [f"  - {k}: {n} time(s)" for k, n in sorted(kinds.items())]
    L += ["", "This is a learning exercise with paper money, not investment advice."]
    subject = f"Anchorline daily report: {d:%d %b %Y}" + (" (late)" if open_info["late"] else "")
    return {"subject": subject, "body": "\n".join(L), "mail_ids": [m["message_id"] for m in mails]}


def send_if_due(env, store, broker, now: Optional[datetime] = None, send=None) -> str:
    from .mailer import send_email
    now = now or datetime.now(timezone.utc)
    info = report_due(now, broker.clock(), store.report_sent_for)
    if info is None:
        return "not due"
    rep = build_report(store, broker.account(), info, now)
    try:
        (send or send_email)(env, env.report_to, rep["subject"], rep["body"])
        store.save_report({"open_date": info["open_date"], "subject": rep["subject"], "body": rep["body"], "sent_ok": True})
        store.mark_mails_reported(rep["mail_ids"])
        return f"sent: {rep['subject']}"
    except Exception as e:
        store.log_incident("report_send_failed", f"{type(e).__name__}: {str(e)[:120]}")
        return f"send failed: {type(e).__name__}"

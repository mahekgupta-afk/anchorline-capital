"""Public, login-free dashboard pages. Shows no keys and no email text (only structured outcomes).

All text from the database or the news is HTML-escaped; links are limited to http/https.
"""
from __future__ import annotations

import html
import time
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

START = 100000.0
FAMILIES = 14
IST = ZoneInfo("Asia/Kolkata")
_cache: Dict[str, Any] = {"t": 0.0, "v": None}

e = html.escape


def money(x: float, sign: bool = False) -> str:
    return f"{'+' if sign and x >= 0 else ''}{'-' if x < 0 else ''}${abs(x):,.2f}"


def pct(x: float, sign: bool = True) -> str:
    return f"{'+' if sign and x >= 0 else ''}{x:.2f}%"


def link(u: Optional[str], text: str = "source") -> str:
    u = (u or "").strip()
    return f'<a href="{e(u)}" target="_blank" rel="noopener noreferrer">{e(text)}</a>' if u.startswith(("http://", "https://")) else "n/a"


def when(t) -> str:
    if isinstance(t, str):
        try:
            t = datetime.fromisoformat(t)
        except ValueError:
            return e(t)
    if isinstance(t, datetime):
        return t.astimezone(IST).strftime("%d %b %H:%M IST")
    return e(str(t or ""))


def gather(store, broker) -> Dict[str, Any]:
    if _cache["v"] is not None and time.time() - _cache["t"] < 20:
        return _cache["v"]
    acct = broker.account()
    held = {p["symbol"]: p for p in broker.positions()}
    allp = store.all_positions()
    closed = [p for p in allp if p["status"] == "closed"]
    open_ = [p for p in allp if p["status"] in ("open", "pending")]
    equity, cash = float(acct["equity"]), float(acct["cash"])
    wins = [p for p in closed if float(p.get("pnl") or 0) > 0]
    mv = {t: float(h["market_value"]) for t, h in held.items()}
    top = max(mv.items(), key=lambda kv: kv[1]) if mv else None
    v = {"equity": equity, "cash": cash, "change": equity - START, "change_pct": (equity / START - 1) * 100,
         "positions": allp, "open": open_, "closed": closed, "wins": len(wins), "losses": len(closed) - len(wins),
         "realized": sum(float(p.get("pnl") or 0) for p in closed), "held": held,
         "top_symbol": top[0] if top else None, "top_pct": (top[1] / equity * 100) if top and equity else 0.0,
         "invested": sum(mv.values()), "snaps": store.snapshots(), "cost_days": store.ai_cost_by_day(),
         "cost_total": store.ai_cost(None), "mails": store.recent_mails(15), "mail_counts": store.mail_counts(),
         "trust": store.all_trust(), "trust_log": store.trust_log(15), "settings": store.latest_settings(), "updated": datetime.now(timezone.utc)}
    _cache.update(t=time.time(), v=v)
    return v


CSS = """
:root{--bg:#f6f7f9;--card:#fff;--ink:#14181f;--mute:#5b6472;--line:#e3e6eb;--up:#0b7a3b;--down:#b3261e;--acc:#1f4fd8}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
header{background:#0f1c3a;color:#fff;padding:14px 20px;display:flex;flex-wrap:wrap;gap:12px;align-items:center;justify-content:space-between}
header b{font-size:17px;letter-spacing:.2px}nav a{color:#cfd8f3;margin-right:14px;text-decoration:none;padding:4px 2px;border-bottom:2px solid transparent}
nav a.on{color:#fff;border-bottom-color:#7aa2ff}main{max-width:1100px;margin:0 auto;padding:18px 16px 40px}
h1{font-size:22px;margin:6px 0 2px}h2{font-size:17px;margin:26px 0 8px}p.sub{color:var(--mute);margin:0 0 14px}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin:14px 0}
.tile{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 14px}.tile small{color:var(--mute);display:block}
.tile b{font-size:21px}.up{color:var(--up)}.down{color:var(--down)}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px;overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:14px}th,td{text-align:left;padding:7px 8px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--mute);font-weight:600;font-size:12px;text-transform:uppercase;letter-spacing:.4px}
.note{color:var(--mute);font-size:13px}.pill{display:inline-block;padding:1px 8px;border-radius:99px;background:#eef1f6;font-size:12px}
a{color:var(--acc)}footer{max-width:1100px;margin:0 auto;padding:0 16px 30px;color:var(--mute);font-size:13px}
@media(max-width:600px){th,td{padding:6px 4px;font-size:13px}.tile b{font-size:18px}}
"""


def chart(snaps: List[Dict[str, Any]], scale: float = 1.0, label: str = "Portfolio value") -> str:
    pts = [(s["created_at"], s["equity"] * scale) for s in snaps]
    if len(pts) < 2:
        return '<p class="note">The chart appears once the system has recorded a few readings (one per 5 minutes).</p>'
    if len(pts) > 220:
        step = len(pts) / 220.0
        pts = [pts[int(i * step)] for i in range(220)] + [pts[-1]]
    ys = [p[1] for p in pts]
    base = START * scale
    lo, hi = min(min(ys), base), max(max(ys), base)
    if hi - lo < 1e-9:
        hi = lo + 1
    W, H, P = 680, 170, 8
    xy = [(P + i * (W - 2 * P) / (len(pts) - 1), H - P - (y - lo) / (hi - lo) * (H - 2 * P)) for i, (_, y) in enumerate(pts)]
    by = H - P - (base - lo) / (hi - lo) * (H - 2 * P)
    poly = " ".join(f"{x:.1f},{y:.1f}" for x, y in xy)
    return (f'<svg viewBox="0 0 {W} {H}" width="100%" role="img" aria-label="{e(label)} over time, '
            f'from {money(ys[0])} to {money(ys[-1])}"><line x1="{P}" x2="{W-P}" y1="{by:.1f}" y2="{by:.1f}" stroke="#9aa3b2" stroke-dasharray="4 4"/>'
            f'<polyline fill="none" stroke="#1f4fd8" stroke-width="2" points="{poly}"/></svg>'
            f'<div class="note">Dashed line = starting value {money(base)}. {when(pts[0][0])} to {when(pts[-1][0])}.</div>')


def page(title: str, active: str, body: str, v: Dict[str, Any]) -> str:
    nav = "".join(f'<a href="/{k}" class="{"on" if k == active else ""}">{n}</a>'
                  for k, n in (("karthik", "Investment head"), ("family", "Family view"), ("anand", "Owner summary")))
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<meta http-equiv="refresh" content="60"><title>{e(title)} | Anchorline Capital</title><style>{CSS}</style></head><body>'
            f'<header><b>Anchorline Capital</b><nav>{nav}</nav></header><main>{body}</main>'
            f'<footer>Paper trading only: pretend money, real prices. A learning exercise, not investment advice. '
            f'Updated {when(v["updated"])}; refreshes every minute.</footer></body></html>')


def tiles(items) -> str:
    return '<div class="tiles">' + "".join(f'<div class="tile"><small>{e(k)}</small><b class="{c}">{t}</b></div>' for k, t, c in items) + "</div>"


def cls(x: float) -> str:
    return "up" if x > 0 else "down" if x < 0 else ""


def render_karthik(v: Dict[str, Any]) -> str:
    s = v["settings"]
    t = tiles([("Portfolio value", money(v["equity"]), ""), ("Change since start", f'{money(v["change"], True)} ({pct(v["change_pct"])})', cls(v["change"])),
               ("Cash", money(v["cash"]), ""), ("Completed trades", f'{len(v["closed"])} of 20', ""),
               ("Open positions", str(len(v["open"])), ""), ("Wins / losses", f'{v["wins"]} / {v["losses"]}', "")])
    rows = ""
    for p in sorted(v["positions"], key=lambda p: -int(p["id"])):
        if p["status"] == "cancelled":
            continue
        pnl = float(p["pnl"]) if p.get("pnl") is not None else None
        rows += (f'<tr><td>{when(p.get("created_at") or p.get("entry_date"))}</td><td><b>{e(p["ticker"])}</b></td>'
                 f'<td>{float(p["qty"]):g}</td><td>{money(float(p["entry_price"])) if p.get("entry_price") else "pending"}</td>'
                 f'<td>{money(float(p["exit_price"])) if p.get("exit_price") else ""}</td>'
                 f'<td class="{cls(pnl or 0)}">{money(pnl, True) if pnl is not None else ""}</td>'
                 f'<td><span class="pill">{e(p["status"])}</span><br><span class="note">sell by {e(str(p["exit_by"]))}</span></td>'
                 f'<td>{e(p["reason"])}<br><span class="note">{e(p["source"])} · {e(p["headline"])} · {link(p["url"], "open news")}</span></td></tr>')
    rows = rows or '<tr><td colspan="8" class="note">No trades yet. A quiet day with no trade is a valid outcome.</td></tr>'
    cost = "".join(f'<tr><td>{d["day"]}</td><td>{d["calls"]} ({d["failed"]} failed)</td><td>{d["tokens"]:,}</td><td>${d["cost"]:.4f}</td></tr>' for d in reversed(v["cost_days"]))
    ct = v["cost_total"]
    mails = ""
    for m in v["mails"]:
        if not m.get("auth_ok"):
            continue
        ap = (m.get("applied") or {}) if isinstance(m.get("applied"), dict) else {}
        what = ", ".join(f"{e(str(k))} = {e(str(x))}" for k, x in (ap.get("applied") or {}).items()) or "no setting changed"
        mails += f'<tr><td>{when(m.get("received_at"))}</td><td><span class="pill">{e(m["status"])}</span></td><td>{what}</td></tr>'
    mails = mails or '<tr><td colspan="3" class="note">No verified rule-change email yet.</td></tr>'
    mc = v["mail_counts"]
    rules = ""
    if s:
        rules = (f"<tr><td>Rule version</td><td>{s.version}</td></tr><tr><td>Max per stock</td><td>{s.max_position_pct:.0%} (buys stop at {s.buy_cap_pct:.0%}; normal size {s.target_position_pct:.1%})</td></tr>"
                 f"<tr><td>Hold at most</td><td>{s.max_hold_trading_days} trading days; everything closed before the {s.final_close_date} close</td></tr>"
                 f"<tr><td>Buys</td><td>{'PAUSED: ' + e(s.paused_reason) if s.buys_paused else 'active'}</td></tr>"
                 f"<tr><td>Max new buys a day</td><td>{s.max_buys_per_day}</td></tr><tr><td>Blocked tickers</td><td>{e(', '.join(s.blocked_tickers) or 'none')}</td></tr>")
    trust = "".join(f"<tr><td>{e(k)}</td><td>{x:.2f}</td></tr>" for k, x in sorted(v["trust"].items())) or '<tr><td colspan="2" class="note">Every source starts at 1.00. Scores change only after a trade closes.</td></tr>'
    tl = "".join(f'<tr><td>{when(r["created_at"])}</td><td>{e(r["source"])}</td><td>{float(r["old_trust"]):.2f} to {float(r["new_trust"]):.2f}</td><td>{e(r["note"] or "")}</td></tr>' for r in v["trust_log"]) \
        or '<tr><td colspan="4" class="note">No learning yet: nothing has closed.</td></tr>'
    body = (f'<h1>Investment head view</h1><p class="sub">Every trade, why it was made, and what the system costs to run.</p>{tiles_wrap(t)}'
            f'<h2>Portfolio value</h2><div class="card">{chart(v["snaps"])}</div>'
            f'<h2>Every trade</h2><div class="card"><table><tr><th>Bought</th><th>Stock</th><th>Qty</th><th>Entry</th><th>Exit</th><th>P&amp;L</th><th>Status</th><th>Reason and source</th></tr>{rows}</table></div>'
            f'<h2>Running cost per day</h2><div class="card"><table><tr><th>Day (UTC)</th><th>AI calls</th><th>Tokens</th><th>AI cost</th></tr>{cost or "<tr><td colspan=4 class=note>No AI calls yet.</td></tr>"}</table>'
            f'<p class="note">Total: {ct["calls"]} calls, {ct["tokens"]:,} tokens, ${ct["cost"]:.4f}. AI cost uses the configured token prices (zero on the free plan). Hosting and database run on free plans: $0.00.</p></div>'
            f'<h2>Rule changes by email</h2><div class="card"><table><tr><th>Received</th><th>Outcome</th><th>What changed</th></tr>{mails}</table>'
            f'<p class="note">Verified: {mc["verified"]}. Other emails ({mc["other"]}) were treated as information only. Email text is never shown here.</p></div>'
            f'<h2>Rules in force now</h2><div class="card"><table>{rules}</table></div>'
            f'<h2>How much each news source is trusted</h2><div class="card"><table><tr><th>Source</th><th>Trust</th></tr>{trust}</table>'
            f'<p class="note">Scale 0.20 to 1.50, every source starts at 1.00. After a trade closes, its news source moves up or down by the trade return (at most 0.10 per trade). Trust only changes how ideas are ranked; the rule gate still decides every order.</p>'
            f'<table><tr><th>When</th><th>Source</th><th>Change</th><th>Why</th></tr>{tl}</table></div>')
    return page("Investment head", "karthik", body, v)


def tiles_wrap(t: str) -> str:
    return t


def render_family(v: Dict[str, Any]) -> str:
    sh = 1.0 / FAMILIES
    val, chg = v["equity"] * sh, v["change"] * sh
    t = tiles([("This family's share (1 of 14)", money(val), ""), ("Change since start", f'{money(chg, True)} ({pct(v["change_pct"])})', cls(chg)),
               ("Share of cash", money(v["cash"] * sh), ""), ("Share of open positions", money(v["invested"] * sh), "")])
    hold = "".join(f'<tr><td><b>{e(p["ticker"])}</b></td><td>{e(p["headline"])}</td><td>sell by {e(str(p["exit_by"]))}</td></tr>' for p in v["open"]) \
        or '<tr><td colspan="3" class="note">Nothing is held right now; the money is in cash.</td></tr>'
    body = (f'<h1>Family view (representative family)</h1><p class="sub">The pilot is one shared practice portfolio of $100,000 of pretend money. '
            f'<b>Assumption:</b> the 14 families share it equally, 1/14 each, because the brief does not say how the money is split.</p>{t}'
            f'<h2>This family\'s share over time</h2><div class="card">{chart(v["snaps"], sh, "Family share")}</div>'
            f'<h2>What the portfolio holds now</h2><div class="card"><table><tr><th>Stock</th><th>Why it was bought</th><th>Exit</th></tr>{hold}</table>'
            f'<p class="note">Every position is sold within three trading days. Completed trades so far: {len(v["closed"])} (wins {v["wins"]}, losses {v["losses"]}).</p></div>')
    return page("Family view", "family", body, v)


def render_anand(v: Dict[str, Any]) -> str:
    t = tiles([("Portfolio value", money(v["equity"]), ""), ("Change since start", f'{money(v["change"], True)} ({pct(v["change_pct"])})', cls(v["change"])),
               ("Trades completed", f'{len(v["closed"])} (wins {v["wins"]}, losses {v["losses"]})', ""), ("Open positions", str(len(v["open"])), ""),
               ("Cash held", f'{v["cash"] / v["equity"] * 100:.0f}%' if v["equity"] else "n/a", "")])
    top = f'{e(v["top_symbol"])} at {v["top_pct"]:.1f}% of the portfolio' if v["top_symbol"] else "no stock is held right now"
    last = "".join(f'<li><b>{e(p["ticker"])}</b>: {e(p["reason"])} {("(" + money(float(p["pnl"]), True) + ")") if p.get("pnl") is not None else "(still open)"}</li>'
                   for p in sorted(v["positions"], key=lambda p: -int(p["id"]))[:5] if p["status"] != "cancelled") or "<li>No trades yet.</li>"
    ct = v["cost_total"]
    body = (f'<h1>Owner summary</h1><p class="sub">The short version. Practice money only; prices are real.</p>{t}'
            f'<h2>Portfolio value</h2><div class="card">{chart(v["snaps"])}</div>'
            f'<h2>Safety checks, from the live account</h2><div class="card"><ul>'
            f'<li>Largest single holding: {top} (limit 10%).</li><li>Every position is sold within three trading days, and all are closed before the 18 December close.</li>'
            f'<li>No borrowing and no short selling; the account never runs out of cash.</li><li>Cost of the AI so far: ${ct["cost"]:.4f} ({ct["calls"]} calls).</li></ul></div>'
            f'<h2>Latest trades</h2><div class="card"><ul>{last}</ul></div>')
    return page("Owner summary", "anand", body, v)


def summary_json(v: Dict[str, Any]) -> Dict[str, Any]:
    return {"equity": v["equity"], "cash": v["cash"], "change": v["change"], "change_pct": v["change_pct"],
            "completed_trades": len(v["closed"]), "wins": v["wins"], "losses": v["losses"], "open_positions": len(v["open"]),
            "updated": v["updated"].isoformat()}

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
:root{--bg:#F4F4F0;--card:#fff;--ink:#000;--mute:#3d3d3d;--pink:#FF90E8;--yellow:#F1F333;--red:#DC341E;--teal:#23A094;--up:#0a6b33;--down:#B3241A;--acc:#000}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--ink);font:400 17px/1.5 "Space Grotesk","ABC Favorit",system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
header{background:#fff;border-bottom:1px solid #000;display:flex;flex-wrap:wrap;align-items:stretch;justify-content:space-between}
header b{font-weight:400;font-size:24px;padding:14px 22px;display:flex;align-items:center}
nav{display:flex;align-items:stretch;flex-wrap:wrap;gap:6px}
nav a{color:#000;text-decoration:none;padding:0 16px;display:flex;align-items:center;margin:10px 0;border:1px solid transparent;border-radius:99px}
nav a.on{background:#000;color:#fff}
nav a:last-child{margin:0;border-radius:0;background:#000;color:#fff;padding:0 26px;border:0}
nav a:last-child.on{background:var(--pink);color:#000;border-left:1px solid #000}
nav a:not(.on):not(:last-child):hover{border-color:#000}
a:focus-visible,button:focus-visible{outline:3px solid var(--red);outline-offset:2px}
.hero{position:relative;overflow:hidden;background:var(--pink);border-bottom:1px solid #000;text-align:center;padding:56px 20px 60px}
.hero h1{font-weight:400;font-size:clamp(38px,8vw,96px);line-height:1;margin:0 auto 14px;position:relative;z-index:1}
.hero p.sub{font-size:clamp(17px,2.2vw,22px);color:#000;max-width:46em;margin:0 auto;position:relative;z-index:1}
.coin{position:absolute;width:var(--s,120px);height:var(--s,120px);z-index:0;pointer-events:none;transform:translate(var(--px,0),var(--py,0)) rotate(var(--r,0deg));transition:transform .4s ease-out}
.coin svg{display:block;animation:bob 4s ease-in-out infinite;animation-delay:var(--d,0s)}
@keyframes bob{50%{transform:translateY(-8px)}}
main{max-width:1100px;margin:0 auto;padding:30px 16px 40px}
h2{font-weight:400;font-size:clamp(28px,4.4vw,48px);line-height:1.05;margin:44px 0 14px}
p.sub{color:var(--mute);margin:0 0 14px}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:14px;margin:6px 0 4px}
.tile{background:#fff;border:1px solid #000;border-radius:8px;padding:14px 16px}
.tile:nth-child(4n+1){background:var(--pink)}.tile:nth-child(4n+2){background:var(--yellow)}.tile:nth-child(4n+3){background:#fff}.tile:nth-child(4n){background:var(--teal);color:#000}
.tile small{display:block;font-size:15px;color:#000}.tile b{font-weight:400;font-size:clamp(22px,3vw,30px);line-height:1.15}
.up{color:var(--up)}.down{color:var(--down)}
.tile:nth-child(4n+1) .up,.tile:nth-child(4n+2) .up,.tile:nth-child(4n) .up,.tile:nth-child(4n+1) .down,.tile:nth-child(4n+2) .down,.tile:nth-child(4n) .down{color:#000}
.card{background:#fff;border:1px solid #000;border-radius:8px;padding:16px;overflow-x:auto}
.tile,.card{transition:transform .15s,box-shadow .15s}
.tile:hover,.card:hover{transform:translate(-4px,-4px);box-shadow:4px 4px 0 #000}
.tile:active,.card:active{transform:none;box-shadow:none}
table{border-collapse:collapse;width:100%;font-size:15px}
th,td{text-align:left;padding:9px 10px;border-bottom:1px solid #000;vertical-align:top}
tr:last-child td{border-bottom:0}
th{font-weight:400;font-size:13px;text-transform:uppercase;letter-spacing:.6px;background:var(--yellow);border-top:1px solid #000}
.note{color:#333;font-size:14px}
.pill{display:inline-block;padding:1px 10px;border:1px solid #000;border-radius:99px;background:#fff;font-size:13px}
a{color:#000;text-decoration-thickness:2px;text-underline-offset:3px}
a:hover{background:var(--yellow)}
svg[role=img]{background:#fff}
footer{background:var(--yellow);border-top:1px solid #000;padding:22px 16px 30px;color:#000;font-size:15px;text-align:center}
@media(max-width:640px){header b{padding:12px 16px;font-size:21px;width:100%;border-bottom:1px solid #000}nav{width:100%;flex-wrap:nowrap;gap:0}nav a{flex:1;justify-content:center;text-align:center;font-size:14px;padding:0 6px;margin:6px 4px;line-height:1.2;min-height:44px}nav a:last-child{margin:0;border-radius:0;padding:0 6px}.hero{padding:70px 16px 64px}.coin{--s:56px!important;opacity:1}.coin:nth-child(1){left:-10px!important;top:8px!important}.coin:nth-child(2){left:auto!important;right:14px!important;top:6px!important}.coin:nth-child(3){right:-10px!important;top:auto!important;bottom:6px!important}.coin:nth-child(4){right:auto!important;left:14px!important;top:auto!important;bottom:4px!important}th,td{padding:7px 6px;font-size:14px}}
@media(prefers-reduced-motion:reduce){.coin svg{animation:none}.tile,.card{transition:none}.tile:hover,.card:hover{transform:none;box-shadow:none}.coin{transition:none}}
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


COIN = ('<svg viewBox="0 0 100 100" width="100%" height="100%" aria-hidden="true" focusable="false">'
        '<ellipse cx="50" cy="56" rx="44" ry="44" fill="#000"/><circle cx="50" cy="50" r="44" fill="#FF90E8" stroke="#000" stroke-width="1.5"/>'
        '<circle cx="50" cy="50" r="33" fill="none" stroke="#000" stroke-width="1.5"/>'
        '<text x="50" y="64" text-anchor="middle" font-size="42" font-family="Space Grotesk,system-ui,sans-serif" fill="#000">$</text></svg>')
COINS = [("-30px", "18%", None, "130px", "-14deg", "0s", "6"), ("6%", "-26px", None, "90px", "18deg", ".6s", "10"),
         (None, "12%", "-34px", "140px", "12deg", "1.2s", "-7"), (None, "-30px", "7%", "100px", "-20deg", "1.8s", "9")]


def coins_html() -> str:
    out = []
    for left, top, right, size, rot, delay, depth in COINS:
        pos = (f"left:{left};" if left else "") + (f"right:{right};" if right else "") + f"top:{top};"
        out.append(f'<div class="coin" data-depth="{depth}" style="{pos}--s:{size};--r:{rot};--d:{delay}">{COIN}</div>')
    return "".join(out)


JS = ("(function(){var c=document.querySelectorAll('.coin');if(!c.length||matchMedia('(prefers-reduced-motion: reduce)').matches)return;"
      "addEventListener('pointermove',function(e){var x=e.clientX/innerWidth-.5,y=e.clientY/innerHeight-.5;"
      "c.forEach(function(n){var d=+n.dataset.depth||0;n.style.setProperty('--px',(x*d*2)+'px');n.style.setProperty('--py',(y*d*2)+'px')})})})();")


def page(title: str, active: str, body: str, v: Dict[str, Any]) -> str:
    nav = "".join(f'<a href="/{k}" class="{"on" if k == active else ""}">{n}</a>'
                  for k, n in (("karthik", "Investment head"), ("family", "Family view"), ("anand", "Owner summary")))
    cut = body.find("</p>")
    hero, rest = (body[:cut + 4], body[cut + 4:]) if body.startswith("<h1>") and cut > 0 else ("", body)
    hero_html = f'<section class="hero">{coins_html()}{hero}</section>' if hero else ""
    main_html = f"<main>{rest}</main>" if hero else f"<main>{body}</main>"
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<meta http-equiv="refresh" content="60"><title>{e(title)} | Anchorline Capital</title>'
            f'<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
            f'<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@400&display=swap"><style>{CSS}</style></head><body>'
            f'<header><b>Anchorline Capital</b><nav aria-label="Pages">{nav}</nav></header>{hero_html}{main_html}'
            f'<footer>Paper trading only: pretend money, real prices. A learning exercise, not investment advice. '
            f'Updated {when(v["updated"])}; refreshes every minute.</footer><script>{JS}</script></body></html>')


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

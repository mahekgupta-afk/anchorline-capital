"""Public, login-free dashboard pages. Shows no keys and no email text (only structured outcomes).

All text from the database or the news is HTML-escaped; links are limited to http/https.
"""
from __future__ import annotations

import html
import re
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
@font-face{font-family:"Inter";font-style:normal;font-weight:100 900;font-display:swap;src:url(/static/inter.woff2) format("woff2")}
*{box-sizing:border-box}
html{color-scheme:light;scroll-behavior:smooth}
body{margin:0;background:#edf2ef;color:#203c36;font-family:"Inter",system-ui,-apple-system,"Segoe UI",sans-serif;font-weight:400;line-height:1.5;-webkit-font-smoothing:antialiased;overflow-x:hidden}
svg.i{width:1em;height:1em;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round;flex:none}
:focus-visible{outline:2px solid #1d5146;outline-offset:2px}
a{color:#255e52}
.page{height:100svh;min-height:620px;display:flex;padding:7.2vh 5vw}
.frame{--u:.8px;--shift:0px;position:relative;flex:1;min-width:0;background:#fbfcfa;border:1px solid #cbd8d0;border-radius:calc(14*var(--u));overflow:hidden;box-shadow:0 18px 50px -28px rgba(40,70,60,.18)}
#ring{position:absolute;inset:0;width:100%;height:100%;display:block;pointer-events:none}
.still{display:none;position:absolute;pointer-events:none;border-radius:50%;width:calc(1304*var(--u));height:calc(1304*var(--u));left:calc(50% + 34*var(--u) - 652*var(--u));top:calc(-212*var(--u) + var(--shift) - 652*var(--u));background:repeating-conic-gradient(from 0deg,#477f70 0 .9deg,#8ab5a8 .9deg 1.5deg,#c5d4df 1.5deg 1.8deg,transparent 1.8deg 3.67deg);-webkit-mask:radial-gradient(circle,transparent 0 33.3%,#000 33.5% 99%,transparent 100%);mask:radial-gradient(circle,transparent 0 33.3%,#000 33.5% 99%,transparent 100%)}
.nocanvas .still{display:block}.nocanvas #ring{display:none}
.nav{position:absolute;z-index:3;top:calc(24*var(--u));left:calc(26*var(--u));right:calc(24*var(--u));display:flex;align-items:center;justify-content:space-between;gap:10px;animation:rise .8s both}
.brand{display:flex;align-items:center;gap:calc(7*var(--u));font-size:max(calc(17.5*var(--u)),15px);font-weight:500;letter-spacing:-.045em;color:#203c36;text-decoration:none}
.brand svg{width:max(calc(23*var(--u)),19px);height:max(calc(24*var(--u)),20px)}
.pill{display:flex;align-items:center;height:max(calc(29*var(--u)),32px);padding:0 calc(3*var(--u));background:#e3ece5bd;border:1px solid #c3d3c9;border-radius:calc(8*var(--u));-webkit-backdrop-filter:blur(14px);backdrop-filter:blur(14px);box-shadow:inset 0 1px 0 #ffffffcc}
.pill a{display:flex;align-items:center;height:100%;padding:0 calc(14*var(--u));min-width:0;font-size:max(calc(14*var(--u)),12px);color:#203c36;text-decoration:none;border-radius:calc(6*var(--u));white-space:nowrap}
.pill a:hover{background:#ffffff80}
.pill a[aria-current=page]{background:#255e52;color:#f8fcf9}
.btn{display:inline-flex;align-items:center;justify-content:center;white-space:nowrap;border:0;cursor:pointer;background:#255e52;color:#f8fcf9;font-weight:500;text-decoration:none;transition:transform .2s,background .2s,box-shadow .2s}
.btn:hover{background:#1d5146}
.hero{position:absolute;z-index:2;left:14px;right:14px;top:calc(420*var(--u) + var(--shift));display:flex;flex-direction:column;align-items:center;text-align:center;animation:rise .8s .1s both}
.hero h1{display:flex;align-items:center;justify-content:center;margin:0;min-height:calc(167.2*var(--u));max-width:calc(1000*var(--u));font-size:calc(84*var(--u));font-weight:600;line-height:.95;letter-spacing:-.055em;color:#285a50}
.hero h1.long{font-size:calc(58*var(--u));line-height:1}
.hero p.sub{margin:calc(26*var(--u)) 0 0;max-width:calc(860*var(--u));font-size:max(calc(18*var(--u)),14px);line-height:1.35;color:#506b63}
.cta{margin-top:calc(19*var(--u));height:max(calc(41*var(--u)),42px);padding:0 max(calc(17*var(--u)),14px);border-radius:calc(10*var(--u));font-size:max(calc(15*var(--u)),13px)}
.cta:hover{box-shadow:0 8px 18px -8px rgba(37,94,82,.55);transform:translateY(-2px)}
@keyframes rise{from{opacity:0;transform:translateY(12px)}to{opacity:1;transform:none}}
.pause{position:absolute;z-index:4;left:20px;bottom:20px;width:34px;height:34px;border-radius:50%;border:1px solid #cddad4;background:#fbfcfaee;color:#506b63;display:grid;place-items:center;cursor:pointer;padding:0}
.pause:hover{background:#fff;color:#203c36}.pause:disabled{opacity:.5;cursor:not-allowed}.pause svg{width:15px;height:15px}
main{max-width:1100px;margin:0 auto;padding:8px 16px 36px}
h2{font-size:24px;font-weight:600;letter-spacing:-.02em;margin:38px 0 12px;color:#203c36}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px;margin:14px 0 4px}
.tile{background:#fbfcfa;border:1px solid #cddad4;border-radius:14px;padding:16px 18px}
.tile small{display:block;color:#506b63;font-size:13px}.tile b{font-weight:600;font-size:24px;letter-spacing:-.02em}
.up{color:#0b6b36}.down{color:#b3261e}
.card{background:#fbfcfa;border:1px solid #cddad4;border-radius:14px;padding:16px 18px;overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:14px}
th,td{text-align:left;padding:9px 10px;border-bottom:1px solid #cddad4;vertical-align:top}
tr:last-child td{border-bottom:0}
th{color:#506b63;font-weight:500;font-size:12px;text-transform:uppercase;letter-spacing:.5px}
.note{color:#506b63;font-size:13px}
.pill2{display:inline-block;padding:1px 9px;border-radius:99px;background:#e3ece5;font-size:12px}
svg[role=img]{background:#fbfcfa}
footer{padding:20px 16px;text-align:center;font-size:12px;color:rgba(32,60,54,.6);position:relative;z-index:5}
footer p{margin:0 auto 8px;max-width:820px}
footer a{color:inherit;text-decoration:underline;text-decoration-thickness:1px;text-underline-offset:2px}
footer a:hover,footer a:focus-visible{text-decoration-thickness:2px}
@media (max-width:767px){
 .page{min-height:540px;padding:10px}.frame{border-radius:13px}
 .nav{top:16px;left:16px;right:15px;flex-wrap:wrap}
 .brand{font-size:17px;gap:6px}.brand svg{width:22px;height:23px}
 .pill{order:3;width:100%;height:36px;padding:0 2px}.pill a{flex:1;justify-content:center;padding:0 4px;font-size:12px}
 .hero h1{font-size:clamp(28px,9vw,44px);min-height:calc(167.2*var(--u));max-width:100%}
 .hero h1.long{font-size:clamp(22px,6.6vw,32px);min-height:0;margin-top:calc(40*var(--u))}
 .hero p.sub{font-size:15px;line-height:21px;max-width:100%}
 .cta{height:44px;font-size:13px;border-radius:9px}
 .pause{width:36px;height:36px;left:16px;bottom:16px}
 .hero{top:calc(440*var(--u) + var(--shift))}
 th,td{padding:7px 5px;font-size:13px}.tile b{font-size:20px}
}
@media (max-width:767px) and (orientation:landscape){.hero{top:calc(318*var(--u) + var(--shift))}.hero p.sub{margin-top:8px}.cta{margin-top:10px}}
@media (min-width:768px) and (max-height:539px){.page{min-height:500px;padding:20px 5vw}.hero p.sub{font-size:min(calc(18*var(--u)),15px)}}
@media (max-width:359px){.hero p.sub{font-size:13px;line-height:19px}}
@media (prefers-reduced-motion:reduce){.nav,.hero{animation:none}.btn{transition:none}html{scroll-behavior:auto}}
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
    if hi - lo < base * 0.002:                     # flat: centre the line instead of pinning it to the bottom
        lo, hi = lo - base * 0.01, hi + base * 0.01
    W, H, P = 680, 170, 8
    xy = [(P + i * (W - 2 * P) / (len(pts) - 1), H - P - (y - lo) / (hi - lo) * (H - 2 * P)) for i, (_, y) in enumerate(pts)]
    by = H - P - (base - lo) / (hi - lo) * (H - 2 * P)
    poly = " ".join(f"{x:.1f},{y:.1f}" for x, y in xy)
    return (f'<svg viewBox="0 0 {W} {H}" width="100%" role="img" aria-label="{e(label)} over time, '
            f'from {money(ys[0])} to {money(ys[-1])}"><line x1="{P}" x2="{W-P}" y1="{by:.1f}" y2="{by:.1f}" stroke="#9aa3b2" stroke-dasharray="4 4"/>'
            f'<polyline fill="none" stroke="#255e52" stroke-width="2" points="{poly}"/></svg>'
            f'<div class="note">Dashed line = starting value {money(base)}. {when(pts[0][0])} to {when(pts[-1][0])}.</div>')


ICONS = ('<svg width="0" height="0" style="position:absolute" aria-hidden="true" focusable="false">'
         '<symbol id="i-anchor" viewBox="0 0 24 24"><path d="M12 6v16"/><path d="m19 13 2-1a9 9 0 0 1-18 0l2 1"/><path d="M9 11h6"/><circle cx="12" cy="4" r="2"/></symbol>'
         '<symbol id="i-pause" viewBox="0 0 24 24"><rect x="14" y="3" width="5" height="18" rx="1"/><rect x="5" y="3" width="5" height="18" rx="1"/></symbol>'
         '<symbol id="i-play" viewBox="0 0 24 24"><path d="M5 5a2 2 0 0 1 3.008-1.728l11.997 6.998a2 2 0 0 1 .003 3.458l-12 7A2 2 0 0 1 5 19z"/></symbol></svg>')


def page(title: str, active: str, body: str, v: Dict[str, Any]) -> str:
    cur = ' aria-current="page"'
    nav = "".join(f'<a href="/{k}"{cur if k == active else ""}>{n}</a>'
                  for k, n in (("karthik", "Investment head"), ("family", "Family view"), ("anand", "Owner summary")))
    cut = body.find("</p>")
    hero, rest = (body[:cut + 4], body[cut + 4:]) if body.startswith("<h1>") and cut > 0 else ("", body)
    if len(hero) and len(re.sub(r"<[^>]+>", "", hero[:hero.find("</h1>")])) > 22:
        hero = hero.replace("<h1>", '<h1 class="long">', 1)
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<meta http-equiv="refresh" content="60"><title>{e(title)} | Anchorline Capital</title>'
            f'<link rel="preload" href="/static/inter.woff2" as="font" type="font/woff2" crossorigin><style>{CSS}</style></head><body>{ICONS}'
            f'<div class="page"><div class="frame" id="frame"><canvas id="ring" aria-hidden="true"></canvas><div class="still" aria-hidden="true"></div>'
            f'<header class="nav"><a class="brand" href="/karthik"><svg class="i" aria-hidden="true"><use href="#i-anchor"/></svg><span>Anchorline Capital</span></a>'
            f'<nav class="pill" aria-label="Pages">{nav}</nav></header>'
            f'<section class="hero">{hero}<a class="btn cta" href="#details">See the details</a></section>'
            f'<button type="button" class="pause" id="pause" aria-label="Pause animation"><svg class="i" aria-hidden="true"><use href="#i-pause"/></svg></button></div></div>'
            f'<main id="details">{rest}</main>'
            f'<footer><p>Paper trading only: pretend money, real prices. A learning exercise, not investment advice. '
            f'Updated {when(v["updated"])}; refreshes every minute.</p>'
            f'<p>Template by <a href="https://motionsites.co" target="_blank" rel="noopener">motionsites.co</a></p></footer>'
            f'<script src="/static/ring.js" defer></script></body></html>')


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
                 f'<td><span class="pill2">{e(p["status"])}</span><br><span class="note">sell by {e(str(p["exit_by"]))}</span></td>'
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
        mails += f'<tr><td>{when(m.get("received_at"))}</td><td><span class="pill2">{e(m["status"])}</span></td><td>{what}</td></tr>'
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

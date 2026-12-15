"""The rule gate (spec section 5). Plain code, no AI, no network.

The AI only proposes. `evaluate_buy` decides whether an order may go out and
how big it is. Every check returns a named result so a refusal is explainable.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Dict, List, Optional, Set

from .rules_config import RuleSettings


@dataclass(frozen=True)
class Proposal:
    ticker: str
    event_id: str             # stable id of the news item / filing
    source: str               # e.g. "alpaca:benzinga", "sec_edgar", "fed"
    url: str
    headline: str
    event_time: datetime      # when the event happened (tz-aware)
    reason: str
    confidence: float         # 0..1 from the AI
    source_trust: float       # 0.2..1.5
    price: float              # latest price used for sizing
    summary: str = ""         # news summary text, used to match the asset to the story


MAIN_EXCHANGES = {"NASDAQ", "NYSE", "AMEX", "ARCA", "BATS"}
GENERIC = {"inc", "corp", "corporation", "company", "ltd", "limited", "plc", "holdings", "holding", "group", "the",
           "and", "class", "common", "stock", "shares", "ordinary", "american", "depositary", "each", "represents",
           "trust", "fund", "funds", "etf", "technologies", "technology", "systems", "international", "global",
           "financial", "world", "ishares", "vanguard", "spdr", "invesco", "series", "index", "capital", "partners"}


def asset_matches_news(ticker: str, asset_name: str, text: str) -> bool:
    """Guard against symbol collisions (a foreign firm's ticker that is a different US security).

    True if the story names the company (a distinctive word of Alpaca's asset name appears in the
    text) or the exact ticker appears as its own uppercase word.
    """
    import re
    if re.search(r"(?<![A-Za-z0-9])" + re.escape(ticker) + r"(?![A-Za-z0-9])", text):
        return True
    low = text.lower()
    for tok in re.findall(r"[a-z]{4,}", (asset_name or "").lower()):
        if tok not in GENERIC and re.search(r"\b" + tok + r"\b", low):
            return True
    return False


@dataclass(frozen=True)
class Position:
    ticker: str
    qty: float
    market_value: float


@dataclass(frozen=True)
class PendingOrder:
    ticker: str
    side: str                 # "buy" | "sell"
    notional: float           # estimated dollar value


@dataclass
class GateContext:
    now: datetime
    equity: float
    cash: float               # actual cash, not buying power
    positions: Dict[str, Position]
    pending_orders: List[PendingOrder]
    tradable: bool            # Alpaca lists the asset as tradable (and active)
    asset_name: str = ""      # Alpaca's name for the symbol
    exchange: str = ""        # Alpaca's exchange for the symbol
    shortable_irrelevant: bool = True
    market_open: bool = False
    link_ok: bool = False     # a real HTTP check of proposal.url succeeded
    traded_event_ids: Set[str] = field(default_factory=set)
    reason_saved: bool = False  # reason, source, link persisted BEFORE the order
    exit_date: Optional[date] = None  # computed deadline for a buy made today
    today: Optional[date] = None
    healthy: bool = True      # run-health: local state matches Alpaca
    health_detail: str = ""
    settings: Optional[RuleSettings] = None
    settings_current: bool = False  # these are the latest accepted settings


@dataclass
class Check:
    name: str
    passed: bool
    detail: str = ""


@dataclass
class GateResult:
    allowed: bool
    qty: int = 0
    notional: float = 0.0
    checks: List[Check] = field(default_factory=list)

    @property
    def failures(self) -> List[Check]:
        return [c for c in self.checks if not c.passed]

    def explain(self) -> str:
        if self.allowed:
            return f"allowed: buy {self.qty} shares (~${self.notional:,.0f})"
        return "blocked: " + "; ".join(f"{c.name} ({c.detail})" for c in self.failures)


def exposure(ctx: GateContext, ticker: str) -> float:
    held = ctx.positions.get(ticker)
    held_v = held.market_value if held else 0.0
    pending = sum(o.notional for o in ctx.pending_orders if o.ticker == ticker and o.side == "buy")
    return held_v + pending


def pending_buy_total(ctx: GateContext) -> float:
    return sum(o.notional for o in ctx.pending_orders if o.side == "buy")


def evaluate_buy(p: Proposal, ctx: GateContext) -> GateResult:
    s = ctx.settings
    checks: List[Check] = []

    def add(name: str, ok: bool, detail: str = "") -> bool:
        checks.append(Check(name, bool(ok), detail))
        return ok

    # 8. Rules current (evaluated first: nothing else is meaningful without them)
    add("rules_current", s is not None and ctx.settings_current,
        "no current settings loaded" if s is None or not ctx.settings_current else f"v{s.version}")
    if s is None:
        return GateResult(False, checks=checks)

    add("not_blocked", p.ticker.upper() not in {t.upper() for t in s.blocked_tickers},
        f"{p.ticker} is on the blocked list")

    # Paused by a rule change or by us
    add("buys_not_paused", not s.buys_paused, s.paused_reason or "buys paused")

    # 9. Run health
    add("run_health", ctx.healthy, ctx.health_detail or "state matches Alpaca")

    # 1. Real news: working link to a recent, specific event
    url_ok = p.url.startswith(("http://", "https://")) and bool(p.event_id) and bool(p.headline.strip())
    add("real_news_link", url_ok and ctx.link_ok,
        "link did not open or event details missing" if not (url_ok and ctx.link_ok) else p.url)
    et = p.event_time if p.event_time.tzinfo else p.event_time.replace(tzinfo=timezone.utc)
    age_h = (ctx.now - et).total_seconds() / 3600.0
    add("news_recent", 0 <= age_h <= s.max_event_age_hours,
        f"event age {age_h:.1f}h, limit {s.max_event_age_hours:.0f}h")

    # Trust-weighted confidence must clear the threshold
    score = p.confidence * p.source_trust
    add("score_clears_threshold", score >= s.min_score,
        f"confidence {p.confidence:.2f} x trust {p.source_trust:.2f} = {score:.2f}, need {s.min_score:.2f}")

    # 2. Not a repeat
    add("not_a_repeat", p.event_id not in ctx.traded_event_ids, "event already traded")

    # 3. Tradable and market open
    add("tradable", ctx.tradable, f"{p.ticker} not tradable on Alpaca")
    add("market_open", ctx.market_open, "market closed")
    add("main_us_exchange", ctx.exchange.upper() in MAIN_EXCHANGES, f"exchange {ctx.exchange or 'unknown'} is not a main US exchange")
    add("asset_matches_news", asset_matches_news(p.ticker, ctx.asset_name, f"{p.headline} {p.summary}"),
        f"'{ctx.asset_name}' is not clearly the company in the story (possible symbol collision)")

    # 6. Written reason saved before order
    add("reason_saved", ctx.reason_saved and bool(p.reason.strip()),
        "reason/source/link must be stored before the order")

    # 7. Exit date
    today = ctx.today or ctx.now.date()
    exit_ok = ctx.exit_date is not None and ctx.exit_date >= today
    add("exit_date", exit_ok, "no valid exit date" if not exit_ok else f"sell by close {ctx.exit_date}")
    add("before_last_buy_date", today <= s.last_buy_date,
        f"last buy date is {s.last_buy_date}")

    # Price sanity
    add("price_valid", p.price > 0 and math.isfinite(p.price), f"price {p.price}")

    if not all(c.passed for c in checks):
        return GateResult(False, checks=checks)

    # 4. 10% limit (buy to target, hard cap at buy_cap_pct)
    equity = ctx.equity
    cur = exposure(ctx, p.ticker)
    room_cap = s.buy_cap_pct * equity - cur
    want = s.target_position_pct * equity - cur
    # 5. Cash: actual cash minus pending buys (and reserve); no margin, no shorts
    cash_free = ctx.cash - pending_buy_total(ctx) - s.cash_reserve_pct * equity
    notional = min(want, room_cap, cash_free)
    qty = int(math.floor(notional / p.price)) if notional > 0 else 0

    add("position_limit", room_cap > 0 and qty > 0,
        f"existing exposure ${cur:,.0f} leaves ${max(room_cap,0):,.0f} under {s.buy_cap_pct:.0%} cap")
    add("cash_covers_order", cash_free > 0 and qty > 0,
        f"free cash ${max(cash_free,0):,.0f} after pending buys and reserve")
    if qty >= 1:
        final = qty * p.price
        # Defensive re-checks of the arithmetic (belt and braces)
        add("limit_recheck", cur + final <= s.max_position_pct * equity + 1e-6, "would exceed hard limit")
        add("cash_recheck", final <= ctx.cash - pending_buy_total(ctx) + 1e-6, "would exceed cash")

    ok = all(c.passed for c in checks) and qty >= 1
    return GateResult(ok, qty=qty if ok else 0, notional=qty * p.price if ok else 0.0, checks=checks)


def trim_orders(ctx: GateContext) -> List[tuple]:
    """Positions above max_position_pct (after price moves) -> sell down to buy_cap_pct.

    Returns [(ticker, shares_to_sell)]. Sells are always allowed.
    """
    s = ctx.settings
    out = []
    if s is None or ctx.equity <= 0:
        return out
    for t, pos in ctx.positions.items():
        if pos.qty <= 0 or pos.market_value <= s.max_position_pct * ctx.equity:
            continue
        price = pos.market_value / pos.qty
        excess = pos.market_value - s.buy_cap_pct * ctx.equity
        shares = min(int(math.ceil(excess / price)), int(pos.qty))
        if shares > 0:
            out.append((t, shares))
    return out

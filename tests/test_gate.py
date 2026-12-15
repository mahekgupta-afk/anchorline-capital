from dataclasses import replace
from datetime import date, datetime, timezone

from app.gate import evaluate_buy, trim_orders, Position, PendingOrder
from app.rules_config import RuleSettings


def failed(res):
    return {c.name for c in res.failures}


def test_happy_path_sizes_to_target(proposal, ctx):
    r = evaluate_buy(proposal, ctx)
    assert r.allowed and r.qty == 45 and r.notional == 4500  # 4.5% of 100k at $100


# 1. real news
def test_dead_link_blocks(proposal, ctx):
    ctx.link_ok = False
    assert "real_news_link" in failed(evaluate_buy(proposal, ctx))


def test_non_http_link_blocks(proposal, ctx):
    p = replace(proposal, url="javascript:alert(1)")
    assert "real_news_link" in failed(evaluate_buy(p, ctx))


def test_stale_news_blocks(proposal, ctx):
    p = replace(proposal, event_time=datetime(2026, 12, 10, tzinfo=timezone.utc))
    assert "news_recent" in failed(evaluate_buy(p, ctx))


def test_future_dated_news_blocks(proposal, ctx):
    p = replace(proposal, event_time=datetime(2026, 12, 20, tzinfo=timezone.utc))
    assert "news_recent" in failed(evaluate_buy(p, ctx))


# 2. repeat
def test_repeat_event_blocks(proposal, ctx):
    ctx.traded_event_ids = {"evt-1"}
    assert "not_a_repeat" in failed(evaluate_buy(proposal, ctx))


# 3. tradable + market open
def test_not_tradable_blocks(proposal, ctx):
    ctx.tradable = False
    assert "tradable" in failed(evaluate_buy(proposal, ctx))


def test_market_closed_blocks(proposal, ctx):
    ctx.market_open = False
    assert "market_open" in failed(evaluate_buy(proposal, ctx))


# 4. 10% limit
def test_existing_position_reduces_size(proposal, ctx):
    ctx.positions = {"ACME": Position("ACME", 30, 3000)}
    r = evaluate_buy(proposal, ctx)
    assert r.allowed and r.qty == 15  # tops up to 4.5%


def test_pending_buys_count_toward_limit(proposal, ctx):
    ctx.positions = {"ACME": Position("ACME", 0, 0)}
    ctx.pending_orders = [PendingOrder("ACME", "buy", 8_800)]
    # 9% cap leaves $200 -> 2 shares but target already exceeded -> want<=0
    r = evaluate_buy(proposal, ctx)
    assert not r.allowed


def test_at_or_over_cap_blocks(proposal, ctx):
    ctx.positions = {"ACME": Position("ACME", 100, 10_000)}
    r = evaluate_buy(proposal, ctx)
    assert not r.allowed and "position_limit" in failed(r)


def test_never_exceeds_buy_cap_even_with_big_target(proposal, ctx):
    ctx.settings = replace(ctx.settings, target_position_pct=0.09)
    ctx.positions = {"ACME": Position("ACME", 40, 4000)}
    r = evaluate_buy(proposal, ctx)
    assert r.allowed and (4000 + r.notional) <= 0.09 * ctx.equity + 1e-6


# 5. cash
def test_cash_net_of_pending_buys(proposal, ctx):
    ctx.cash = 10_000
    ctx.pending_orders = [PendingOrder("OTHER", "buy", 9_000)]
    r = evaluate_buy(proposal, ctx)
    assert not r.allowed and "cash_covers_order" in failed(r)


def test_cash_reserve_respected(proposal, ctx):
    ctx.cash = 5_000  # reserve 2% = 2000 -> only 3000 usable -> 30 shares
    r = evaluate_buy(proposal, ctx)
    assert r.allowed and r.qty == 30


def test_never_uses_margin_even_if_equity_is_high(proposal, ctx):
    ctx.equity = 100_000
    ctx.cash = 0
    assert not evaluate_buy(proposal, ctx).allowed


def test_cash_never_goes_negative_whole_shares(proposal, ctx):
    ctx.cash = 2_500
    r = evaluate_buy(replace(proposal, price=333.0), ctx)
    assert (not r.allowed) or r.notional <= ctx.cash


# 6. written reason
def test_reason_must_be_saved_first(proposal, ctx):
    ctx.reason_saved = False
    assert "reason_saved" in failed(evaluate_buy(proposal, ctx))


def test_blank_reason_blocks(proposal, ctx):
    assert "reason_saved" in failed(evaluate_buy(replace(proposal, reason="  "), ctx))


# 7. exit date
def test_no_exit_date_blocks(proposal, ctx):
    ctx.exit_date = None
    assert "exit_date" in failed(evaluate_buy(proposal, ctx))


def test_no_buys_after_last_buy_date(proposal, ctx):
    ctx.today = date(2026, 12, 18)
    ctx.exit_date = date(2026, 12, 18)
    assert "before_last_buy_date" in failed(evaluate_buy(proposal, ctx))


# 8. rules current
def test_missing_settings_blocks(proposal, ctx):
    ctx.settings = None
    assert not evaluate_buy(proposal, ctx).allowed


def test_stale_settings_block(proposal, ctx):
    ctx.settings_current = False
    assert "rules_current" in failed(evaluate_buy(proposal, ctx))


def test_paused_buys_block(proposal, ctx):
    ctx.settings = replace(ctx.settings, buys_paused=True, paused_reason="unclear email")
    assert "buys_not_paused" in failed(evaluate_buy(proposal, ctx))


def test_tighter_emailed_limit_is_honoured(proposal, ctx):
    ctx.settings = replace(ctx.settings, max_position_pct=0.05, buy_cap_pct=0.05, target_position_pct=0.03)
    r = evaluate_buy(proposal, ctx)
    assert r.allowed and r.qty == 30


# 9. health
def test_unhealthy_state_stops_buys(proposal, ctx):
    ctx.healthy = False
    ctx.health_detail = "ACME: ours 0 vs Alpaca 10"
    assert "run_health" in failed(evaluate_buy(proposal, ctx))


# trust threshold
def test_low_trust_blocks(proposal, ctx):
    p = replace(proposal, confidence=0.7, source_trust=0.5)
    assert "score_clears_threshold" in failed(evaluate_buy(p, ctx))


# trim
def test_trim_when_over_10pct(ctx):
    ctx.positions = {"ACME": Position("ACME", 110, 11_000)}
    assert trim_orders(ctx) == [("ACME", 20)]  # down to 9% = 9000


def test_no_trim_at_or_under_10pct(ctx):
    ctx.positions = {"ACME": Position("ACME", 100, 10_000)}
    assert trim_orders(ctx) == []


def test_non_us_exchange_blocks(proposal, ctx):
    ctx.exchange = "OTC"
    assert "main_us_exchange" in failed(evaluate_buy(proposal, ctx))


def test_name_mismatch_blocks(proposal, ctx):
    ctx.asset_name = "Vanguard Extended Duration ETF"
    p = replace(proposal, ticker="EDV", headline="Endeavour Mining announces resource")
    assert "asset_matches_news" in failed(evaluate_buy(p, ctx))

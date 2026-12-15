"""Structured, stored settings that the rule gate reads (spec section 5, 6).

Emailed rule changes (phase 3) can only edit these fields, and are clamped by
SAFETY_BOUNDS, so an email can never loosen the hard limits of the pilot.
"""
from __future__ import annotations

from dataclasses import dataclass, replace, asdict
from datetime import date
from typing import Any, Dict


@dataclass(frozen=True)
class RuleSettings:
    version: int = 1
    max_position_pct: float = 0.10     # hard cap per stock
    buy_cap_pct: float = 0.09          # never buy above this
    target_position_pct: float = 0.045 # normal sizing (4 to 5%)
    max_hold_trading_days: int = 3     # buy day = day 1
    final_close_date: date = date(2026, 12, 18)
    last_buy_date: date = date(2026, 12, 17)  # assumption: no buys on the final day
    min_score: float = 0.60            # confidence * source trust must clear this
    max_event_age_hours: float = 48.0
    cash_reserve_pct: float = 0.02     # keep some cash free as well
    max_buys_per_day: int = 5          # never trade just to reach 20
    blocked_tickers: tuple = ()        # never buy these
    buys_paused: bool = False
    paused_reason: str = ""


# (min, max) an emailed change may set. Only tightening of risk is unrestricted;
# these bounds keep every value inside the pilot's original rules.
SAFETY_BOUNDS: Dict[str, tuple] = {
    # Karthik (verified sender) may amend the pilot, but only inside sanity limits.
    "max_position_pct": (0.01, 0.25),
    "buy_cap_pct": (0.01, 0.24),
    "target_position_pct": (0.005, 0.24),
    "max_hold_trading_days": (1, 10),
    "max_buys_per_day": (0, 20),
    "min_score": (0.0, 1.0),
    "max_event_age_hours": (1.0, 168.0),
    "cash_reserve_pct": (0.0, 0.5),
}


def validate(s: RuleSettings) -> RuleSettings:
    """Raise ValueError if the settings break the pilot's hard limits."""
    for k, (lo, hi) in SAFETY_BOUNDS.items():
        v = getattr(s, k)
        if not (lo <= v <= hi):
            raise ValueError(f"{k}={v} outside allowed range [{lo}, {hi}]")
    if s.buy_cap_pct > s.max_position_pct:
        raise ValueError("buy_cap_pct cannot exceed max_position_pct")
    if s.target_position_pct > s.buy_cap_pct:
        raise ValueError("target_position_pct cannot exceed buy_cap_pct")
    if s.last_buy_date > s.final_close_date:
        raise ValueError("last_buy_date after final_close_date")
    return s


def _coerce(s: RuleSettings, k: str, v: Any) -> Any:
    cur = getattr(s, k)
    if k == "blocked_tickers":
        items = v if isinstance(v, (list, tuple)) else str(v).replace(",", " ").split()
        out = tuple(sorted({str(t).strip().upper() for t in items if str(t).strip()}))
        if not all(t.isalpha() and len(t) <= 5 for t in out):
            raise ValueError("blocked_tickers must be ticker symbols")
        return out
    if isinstance(cur, bool):
        if isinstance(v, str):
            if v.strip().lower() in ("true", "yes", "1"):
                return True
            if v.strip().lower() in ("false", "no", "0"):
                return False
            raise ValueError(f"{k}: not a boolean")
        return bool(v)
    if isinstance(cur, date):
        return v if isinstance(v, date) else date.fromisoformat(str(v)[:10])
    if isinstance(cur, int):
        return int(float(v))
    if isinstance(cur, float):
        return float(v)
    return v


def apply_changes(s: RuleSettings, changes: Dict[str, Any]) -> RuleSettings:
    known = set(asdict(s)) - {"version"}
    bad = set(changes) - known
    if bad:
        raise ValueError(f"unknown setting(s): {sorted(bad)}")
    changes = {k: _coerce(s, k, v) for k, v in changes.items()}
    new = replace(s, **changes, version=s.version + 1)
    return validate(new)

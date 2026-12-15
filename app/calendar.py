"""Trading-day maths. Trading days come from Alpaca's calendar endpoint."""
from __future__ import annotations

from datetime import date
from typing import List


def exit_deadline(buy_day: date, trading_days: List[date], max_hold: int, final_close: date) -> date:
    """Day 1 is the buy day; sell no later than the close of day `max_hold`.

    Never later than `final_close`. If the calendar does not reach far enough
    we fall back to the earlier of the known last day and final_close.
    """
    days = sorted(d for d in trading_days if d >= buy_day)
    if not days or days[0] != buy_day:
        raise ValueError(f"{buy_day} is not a trading day in the supplied calendar")
    idx = max_hold - 1
    d = days[idx] if idx < len(days) else days[-1]
    return min(d, final_close)


def trading_days_left(today: date, deadline: date, trading_days: List[date]) -> int:
    """Trading days from today to deadline, both included."""
    return sum(1 for d in trading_days if today <= d <= deadline)

"""Phase 5: source-trust learning. Plain code, no AI.

After a trade CLOSES, the source that triggered it is nudged by the trade's return:
  delta = clamp(return_pct * 4, -0.10, +0.10)      (a +2.5% trade earns +0.10; a -2.5% trade costs 0.10)
  trust = clamp(trust + delta, 0.2, 1.5)           (every source starts at 1.0)
Each position is learned from once. Every change is written to trust_log.
Trust only changes how proposals are ranked; it never bypasses the rule gate.
"""
from __future__ import annotations

from typing import Any, Dict, Optional

TRUST_MIN, TRUST_MAX, TRUST_START = 0.2, 1.5, 1.0
GAIN, STEP_CAP = 4.0, 0.10


def clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def learn_from_close(store, position: Dict[str, Any], pnl: Optional[float]) -> Optional[Dict[str, Any]]:
    src = position.get("source")
    entry, qty = position.get("entry_price"), position.get("qty")
    if not src or pnl is None or not entry or not qty:
        return None
    if store.trust_logged(position["id"]):
        return None
    ret = float(pnl) / (float(entry) * float(qty))
    old = store.get_trust(src)
    new = round(clamp(old + clamp(ret * GAIN, -STEP_CAP, STEP_CAP), TRUST_MIN, TRUST_MAX), 4)
    note = f"{position['ticker']} closed {ret * 100:+.2f}%"
    store.set_trust(src, new)
    store.log_trust({"position_id": position["id"], "source": src, "old_trust": old, "new_trust": new,
                     "ret_pct": ret * 100, "note": note})
    return {"source": src, "old": old, "new": new, "note": note}

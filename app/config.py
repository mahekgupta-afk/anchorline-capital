"""Settings from environment variables. Paper trading only."""
from __future__ import annotations

import os
from dataclasses import dataclass

PAPER_URL = "https://paper-api.alpaca.markets"


class UnsafeConfig(RuntimeError):
    pass


def assert_paper(base_url: str) -> str:
    """Hard rule 1: refuse anything except the Alpaca paper API."""
    if (base_url or "").strip().rstrip("/") != PAPER_URL:
        raise UnsafeConfig(
            f"Refusing to start: ALPACA_BASE_URL must be {PAPER_URL}, got {base_url!r}"
        )
    return PAPER_URL


@dataclass(frozen=True)
class Env:
    alpaca_base_url: str
    alpaca_data_url: str
    alpaca_key_id: str
    alpaca_secret_key: str
    database_url: str
    anthropic_api_key: str
    claude_model: str
    sec_contact_email: str = ""
    gemini_api_key: str = ""
    gemini_model: str = ""
    gemini_fallback_model: str = ""
    gemini_price_in_per_m: float = 0.0
    gemini_price_out_per_m: float = 0.0
    ai_daily_call_cap: int = 300
    gmail_address: str = ""
    gmail_app_password: str = ""
    report_to: str = "squad_1@pg27.mesaschool.co"
    mail_send: bool = True            # False on hosts that block outbound mail; an external job sends instead
    rule_change_from: str = "squad_1@pg27.mesaschool.co"

    @staticmethod
    def load(environ=None) -> "Env":
        e = os.environ if environ is None else environ
        base = assert_paper(e.get("ALPACA_BASE_URL", PAPER_URL))
        return Env(
            alpaca_base_url=base,
            alpaca_data_url=e.get("ALPACA_DATA_URL", "https://data.alpaca.markets"),
            alpaca_key_id=e.get("ALPACA_KEY_ID", ""),
            alpaca_secret_key=e.get("ALPACA_SECRET_KEY", ""),
            database_url=e.get("DATABASE_URL", ""),
            anthropic_api_key=e.get("ANTHROPIC_API_KEY", ""),
            claude_model=e.get("CLAUDE_MODEL", "claude-sonnet-5-5"),
            sec_contact_email=e.get("SEC_CONTACT_EMAIL", ""),
            gemini_api_key=e.get("GEMINI_API_KEY", ""),
            gemini_model=e.get("GEMINI_MODEL", ""),
            gemini_fallback_model=e.get("GEMINI_FALLBACK_MODEL", "gemini-3.5-flash-lite"),
            gemini_price_in_per_m=float(e.get("GEMINI_PRICE_IN_PER_M") or 0),
            gemini_price_out_per_m=float(e.get("GEMINI_PRICE_OUT_PER_M") or 0),
            ai_daily_call_cap=int(e.get("AI_DAILY_CALL_CAP") or 300),
            gmail_address=e.get("GMAIL_ADDRESS", ""),
            gmail_app_password=e.get("GMAIL_APP_PASSWORD", "").replace(" ", ""),
            report_to=(e.get("REPORT_TO") or "squad_1@pg27.mesaschool.co").strip(),
            mail_send=(e.get("MAIL_SEND") or "on").strip().lower() not in ("off", "0", "false", "no"),
            rule_change_from=(e.get("RULE_CHANGE_FROM") or "squad_1@pg27.mesaschool.co").strip().lower(),
        )

    def require_alpaca(self) -> None:
        if not (self.alpaca_key_id and self.alpaca_secret_key):
            raise UnsafeConfig("ALPACA_KEY_ID and ALPACA_SECRET_KEY are not set")

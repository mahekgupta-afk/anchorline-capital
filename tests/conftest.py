from datetime import date, datetime, timezone
import pytest

from app.gate import GateContext, Proposal, Position
from app.rules_config import RuleSettings

NOW = datetime(2026, 12, 15, 15, 0, tzinfo=timezone.utc)


@pytest.fixture
def proposal():
    return Proposal(ticker="ACME", event_id="evt-1", source="alpaca:benzinga",
                    url="https://example.com/news/1", headline="ACME raises guidance",
                    event_time=datetime(2026, 12, 15, 13, 0, tzinfo=timezone.utc),
                    reason="Guidance raised 10%", confidence=0.8, source_trust=1.0, price=100.0)


@pytest.fixture
def ctx():
    return GateContext(now=NOW, equity=100_000, cash=100_000, positions={}, pending_orders=[],
                       tradable=True, asset_name="Acme Robotics, Inc.", exchange="NASDAQ", market_open=True, link_ok=True, reason_saved=True,
                       exit_date=date(2026, 12, 17), today=date(2026, 12, 15),
                       settings=RuleSettings(), settings_current=True)

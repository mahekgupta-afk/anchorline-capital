from datetime import date, datetime, timezone

from app import dashboard as d
from app.rules_config import RuleSettings
from app.store import MemoryStore


class B:
    def account(self): return {"equity": "101400", "cash": "90000"}
    def positions(self): return [{"symbol": "ACME", "qty": "45", "market_value": "4600"}]


def setup():
    d._cache.update(t=0.0, v=None)
    s = MemoryStore()
    s.save_settings(RuleSettings())
    s.add_position({"ticker": "ACME", "qty": 45, "entry_price": 100.0, "exit_by": date(2026, 12, 17), "event_id": "e1",
                    "source": "alpaca:benzinga", "url": "https://x.test/a", "headline": "ACME <script>alert(1)</script> wins",
                    "reason": "Big contract <img src=x onerror=alert(2)>", "status": "open"})
    s.add_position({"ticker": "OLD", "qty": 10, "entry_price": 50.0, "exit_price": 55.0, "pnl": 50.0, "exit_by": date(2026, 12, 16),
                    "event_id": "e2", "source": "sec:8-K", "url": "javascript:alert(3)", "headline": "h", "reason": "r", "status": "closed"})
    s.save_mail({"message_id": "<m1>", "from_addr": "squad_1@pg27.mesaschool.co", "subject": "SECRET SUBJECT", "auth_ok": True,
                 "status": "applied", "applied": {"applied": {"max_position_pct": "0.05"}}, "note": "SECRET BODY TEXT",
                 "received_at": datetime(2026, 12, 15, tzinfo=timezone.utc)})
    s.save_snapshot(100000, 100000); s.save_snapshot(101400, 90000)
    return s


def pages():
    s = setup()
    v = d.gather(s, B())
    return v, d.render_karthik(v), d.render_family(v), d.render_anand(v)


def test_pages_render_with_expected_numbers():
    v, k, f, a = pages()
    assert "$101,400.00" in k and "1 of 20" in k and "Big contract" in k
    assert "$7,242.86" in f and "1/14" in f and "Assumption" in f          # 101400 / 14
    assert "Owner summary" in a and "ACME at" in a


def test_untrusted_text_is_escaped_and_bad_links_dropped():
    _, k, f, a = pages()
    for page in (k, f, a):
        assert "<script>alert(1)" not in page and "<img src=x" not in page
    assert "javascript:alert" not in k


def test_no_email_text_or_secrets_shown():
    _, k, f, a = pages()
    for page in (k, f, a):
        assert "SECRET SUBJECT" not in page and "SECRET BODY" not in page
        assert "squad_1@" not in page
    assert "max_position_pct = 0.05" in k
    import re
    assert not re.search(r"(AIza|PK[A-Z0-9]{18}|postgresql://|APCA)", k + f + a)


def test_chart_and_cost_sections_present():
    _, k, _, _ = pages()
    assert "<polyline" in k and "Running cost per day" in k

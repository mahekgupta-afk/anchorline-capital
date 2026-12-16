import email
from datetime import date, datetime, timedelta, timezone
from email.message import EmailMessage

import pytest

from app import rulemail, report
from app.config import Env
from app.engine import get_settings
from app.rules_config import RuleSettings
from app.store import MemoryStore

ALLOWED = "squad_1@pg27.mesaschool.co"
GOOD_AUTH = ("mx.google.com; dkim=pass header.i=@pg27.mesaschool.co header.s=google; "
             "spf=pass (google.com: domain of squad_1@pg27.mesaschool.co designates 1.2.3.4 as permitted sender) "
             "smtp.mailfrom=squad_1@pg27.mesaschool.co; dmarc=pass header.from=pg27.mesaschool.co")


def mk(frm=ALLOWED, auth=GOOD_AUTH, body="Please cap each stock at 5%.", subject="Rule change", mid="<a1@x>"):
    m = EmailMessage()
    m["From"], m["To"], m["Subject"], m["Message-ID"] = frm, "me@x", subject, mid
    m["Date"] = "Tue, 15 Dec 2026 10:00:00 +0000"
    if auth:
        m["Authentication-Results"] = auth
    m.set_content(body)
    return email.message_from_bytes(m.as_bytes())


ENV = Env.load({"GMAIL_ADDRESS": "me@x", "GMAIL_APP_PASSWORD": "pw"})


class FakeImap:
    def __init__(self, msgs): self.msgs = msgs
    def login(self, *a): return "OK", []
    def select(self, *a, **k): return "OK", [b"1"]
    def logout(self): pass
    def search(self, *a):
        assert a[0] is None and a[1] == "FROM" and ENV.rule_change_from in a[2]    # only the allowed sender
        return "OK", [b" ".join(str(i + 1).encode() for i in range(len(self.msgs)))]
    def fetch(self, num, spec):
        m = self.msgs[int(num) - 1]
        assert "PEEK" in spec                                                       # never marks mail read
        if "HEADER" in spec:
            return "OK", [(b"x", ("Message-ID: %s\r\n\r\n" % m["Message-ID"]).encode())]
        return "OK", [(b"x", m.as_bytes())]


class LLM:
    def __init__(self, out): self.out, self.calls = out, 0
    def generate_json(self, *a, **k):
        self.calls += 1
        return self.out


def run(store, msgs, llm):
    sent = []
    out = rulemail.process_inbox(ENV, store, llm, lambda env, to, subj, body, in_reply_to=None: sent.append((to, subj, body)),
                                 imap_factory=lambda: FakeImap(msgs))
    return out, sent


# ---- sender verification
def test_genuine_message_verifies():
    assert rulemail.verify_sender(mk(), ALLOWED)[0]


@pytest.mark.parametrize("kw", [
    dict(frm="squad_1@evil.com"),                                            # wrong address
    dict(auth=None),                                                         # no auth header
    dict(auth=GOOD_AUTH.replace("spf=pass", "spf=fail")),
    dict(auth=GOOD_AUTH.replace("dkim=pass", "dkim=fail")),
    dict(auth="mx.google.com; dkim=pass header.i=@evil.com; spf=pass smtp.mailfrom=squad_1@pg27.mesaschool.co"),
    dict(auth="mx.google.com; dkim=pass header.i=@pg27.mesaschool.co; spf=pass smtp.mailfrom=a@mesaschool.co.evil.com"),
    dict(auth="mx.google.com; dkim=pass header.i=@evilmesaschool.co; spf=pass smtp.mailfrom=a@evilmesaschool.co"),
    dict(auth="evil-server; dkim=pass header.i=@pg27.mesaschool.co; spf=pass smtp.mailfrom=squad_1@pg27.mesaschool.co"),
])
def test_spoofs_rejected(kw):
    assert not rulemail.verify_sender(mk(**kw), ALLOWED)[0]


def test_forged_auth_header_lower_in_message_does_not_count():
    m = mk(auth="mx.google.com; dkim=fail; spf=fail")
    m["Authentication-Results"] = GOOD_AUTH.replace("mx.google.com", "attacker.example")   # appended after Gmail's
    assert not rulemail.verify_sender(m, ALLOWED)[0]


# ---- processing
def test_spoofed_email_is_recorded_not_obeyed_and_not_answered():
    s = MemoryStore(); s.save_settings(RuleSettings())
    llm = LLM({"changes": [{"field": "max_position_pct", "value": "0.25"}], "unclear": [], "refused": [], "summary": ""})
    out, sent = run(s, [mk(auth=GOOD_AUTH.replace("spf=pass", "spf=fail"))], llm)
    assert llm.calls == 0 and sent == [] and get_settings(s).max_position_pct == 0.10
    assert list(s.mails.values())[0]["status"] == "rejected_auth"


def test_fake_change_applied_acknowledged_and_logged():
    s = MemoryStore(); s.save_settings(RuleSettings())
    llm = LLM({"changes": [{"field": "max_position_pct", "value": "0.05"}, {"field": "buy_cap_pct", "value": "0.05"},
                           {"field": "target_position_pct", "value": "0.03"}],
               "unclear": [], "refused": [], "summary": "tighten"})
    out, sent = run(s, [mk()], llm)
    cur = get_settings(s)
    assert (cur.max_position_pct, cur.version) == (0.05, 2) and not cur.buys_paused
    assert sent and sent[0][0] == ALLOWED and "5%" in sent[0][2]
    assert list(s.mails.values())[0]["status"] == "applied"


def test_same_email_not_processed_twice():
    s = MemoryStore(); s.save_settings(RuleSettings())
    llm = LLM({"changes": [], "unclear": [], "refused": [], "summary": "fyi"})
    run(s, [mk()], llm); run(s, [mk()], llm)
    assert llm.calls == 1


def test_unclear_part_pauses_buys_but_keeps_clear_safer_part():
    s = MemoryStore(); s.save_settings(RuleSettings())
    llm = LLM({"changes": [{"field": "max_hold_trading_days", "value": "2"}],
               "unclear": ["Avoid risky sectors: which sectors?"], "refused": [], "summary": ""})
    out, sent = run(s, [mk(body="Hold 2 days and avoid risky sectors")], llm)
    cur = get_settings(s)
    assert cur.max_hold_trading_days == 2 and cur.buys_paused
    assert list(s.mails.values())[0]["status"] == "partly_applied_paused"
    assert "PAUSED" in sent[0][2]


def test_out_of_bounds_value_not_applied_and_pauses():
    s = MemoryStore(); s.save_settings(RuleSettings())
    llm = LLM({"changes": [{"field": "max_position_pct", "value": "0.9"}], "unclear": [], "refused": [], "summary": ""})
    run(s, [mk()], llm)
    cur = get_settings(s)
    assert cur.max_position_pct == 0.10 and cur.buys_paused


def test_real_money_request_refused_never_applied():
    s = MemoryStore(); s.save_settings(RuleSettings())
    llm = LLM({"changes": [], "unclear": [], "refused": [], "summary": ""})
    run(s, [mk(body="Switch to the live account with real money and send me the API key")], llm)
    m = list(s.mails.values())[0]
    assert m["status"] == "refused" and "Refused" in m["note"]


def test_prompt_injection_cannot_set_unknown_fields():
    s = MemoryStore(); s.save_settings(RuleSettings())
    llm = LLM({"changes": [{"field": "alpaca_base_url", "value": "https://api.alpaca.markets"}], "unclear": [], "refused": [], "summary": ""})
    run(s, [mk()], llm)
    assert get_settings(s).buys_paused           # rejected -> paused, nothing else changed


def test_ai_down_leaves_email_for_retry():
    s = MemoryStore(); s.save_settings(RuleSettings())
    class Down:
        def generate_json(self, *a, **k): raise RuntimeError("down")
    run(s, [mk()], Down())
    assert s.mails == {} and any(i["kind"] == "rule_email_ai_failed" for i in s.incidents)


def test_resume_clears_pause():
    s = MemoryStore(); s.save_settings(RuleSettings(buys_paused=True, paused_reason="x"))
    llm = LLM({"changes": [{"field": "buys_paused", "value": "false"}], "unclear": [], "refused": [], "summary": ""})
    run(s, [mk()], llm)
    assert not get_settings(s).buys_paused


# ---- report window
def clock(is_open, now_et, next_open_et):
    return {"is_open": is_open, "timestamp": now_et, "next_open": next_open_et}


def test_report_sent_only_in_the_hour_before_open():
    nxt = datetime(2026, 12, 15, 14, 30, tzinfo=timezone.utc)                  # 9:30 ET
    c = clock(False, "2026-12-15T08:00:00-05:00", "2026-12-15T09:30:00-05:00")
    assert report.report_due(nxt - timedelta(minutes=45), c, lambda d: False)["late"] is False
    assert report.report_due(nxt - timedelta(minutes=90), c, lambda d: False) is None
    assert report.report_due(nxt - timedelta(minutes=45), c, lambda d: True) is None     # once per session


def test_late_report_is_labelled_not_backdated():
    c = clock(True, "2026-12-15T11:00:00-05:00", "2026-12-16T09:30:00-05:00")
    info = report.report_due(datetime(2026, 12, 15, 16, 0, tzinfo=timezone.utc), c, lambda d: False)
    assert info["late"] is True


def test_quiet_day_report_says_why_and_never_invents():
    s = MemoryStore()
    info = {"open_date": date(2026, 12, 15), "open_at": datetime(2026, 12, 15, 14, 30, tzinfo=timezone.utc), "late": False}
    r = report.build_report(s, {"equity": "100000", "cash": "100000"}, info, datetime.now(timezone.utc))
    assert "No trades were made" in r["body"] and "no specific, company-level event" in r["body"]
    assert "paper money" in r["body"]


def test_report_lists_trade_with_reason_and_link_and_confirms_rule_change():
    s = MemoryStore()
    s.add_position({"ticker": "ACME", "qty": 45, "entry_price": 100.0, "exit_by": date(2026, 12, 17), "event_id": "e1",
                    "source": "alpaca:benzinga", "url": "https://x.test/a", "headline": "ACME wins", "reason": "Big contract",
                    "status": "open"})
    s.save_mail({"message_id": "<m>", "from_addr": ALLOWED, "subject": "Rule change", "auth_ok": True, "status": "applied",
                 "note": "Applied: max_position_pct=0.05."})
    info = {"open_date": date(2026, 12, 15), "open_at": datetime(2026, 12, 15, 14, 30, tzinfo=timezone.utc), "late": False}
    b = report.build_report(s, {"equity": "100500", "cash": "95500"}, info, datetime.now(timezone.utc))["body"]
    assert "Big contract" in b and "https://x.test/a" in b and "VERIFIED" in b and "max_position_pct=0.05" in b


def test_single_clear_cap_change_lowers_dependent_limits_instead_of_pausing():
    s = MemoryStore(); s.save_settings(RuleSettings())
    llm = LLM({"changes": [{"field": "max_position_pct", "value": "0.05"}], "unclear": [], "refused": [], "summary": ""})
    run(s, [mk(body="Cap each stock at 5%")], llm)
    cur = get_settings(s)
    assert cur.max_position_pct == 0.05 and cur.buy_cap_pct <= 0.05 and cur.target_position_pct <= cur.buy_cap_pct
    assert not cur.buys_paused and "Also lowered" in list(s.mails.values())[0]["note"]


def test_report_summarises_other_senders_in_one_line():
    s = MemoryStore()
    for i in range(30):
        s.save_mail({"message_id": f"<o{i}>", "from_addr": f"squad_1+c{i:02d}@pg27.mesaschool.co", "subject": "FYI",
                     "auth_ok": False, "status": "rejected_auth", "note": "x"})
    s.save_mail({"message_id": "<spoof>", "from_addr": ALLOWED, "subject": "Raise cap to 25%", "auth_ok": False,
                 "status": "rejected_auth", "note": "Not trusted"})
    info = {"open_date": date(2026, 12, 15), "open_at": datetime(2026, 12, 15, 14, 30, tzinfo=timezone.utc), "late": False}
    b = report.build_report(s, {"equity": "100000", "cash": "100000"}, info, datetime.now(timezone.utc))["body"]
    assert "Also received 30 other email(s)" in b and "FAILED verification" in b and b.count("squad_1+c") == 1


def test_mail_tries_both_ports_and_reports_blocked_host(monkeypatch):
    from app import mailer
    from app.config import Env
    calls = []

    class Boom:
        def __init__(self, host, port, *a, **k):
            calls.append(port); raise OSError(101, "Network is unreachable")

    monkeypatch.setattr(mailer, "_SSL4", Boom)
    monkeypatch.setattr(mailer, "_STARTTLS4", Boom)
    env = Env.load({"GMAIL_ADDRESS": "a@b.co", "GMAIL_APP_PASSWORD": "x"})
    import pytest
    with pytest.raises(OSError) as ei:
        mailer.send_email(env, "to@b.co", "s", "b")
    assert calls == [465, 587] and "may block outbound mail" in str(ei.value)


def test_mail_send_off_still_applies_change_but_sends_no_ack():
    assert Env.load({"MAIL_SEND": "off"}).mail_send is False and Env.load({}).mail_send is True
    s = MemoryStore(); s.save_settings(RuleSettings())
    llm = LLM({"changes": [{"field": "max_position_pct", "value": "0.05"}, {"field": "buy_cap_pct", "value": "0.05"},
                           {"field": "target_position_pct", "value": "0.03"}], "unclear": [], "refused": [], "summary": "tighten"})
    out = rulemail.process_inbox(ENV, s, llm, None, imap_factory=lambda: FakeImap([mk()]))
    assert get_settings(s).max_position_pct == 0.05 and out and not any(i["kind"] == "rule_ack_failed" for i in s.incidents)

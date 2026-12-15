"""Build today's report from live data and print it. Sends nothing."""
import os, sys
from datetime import datetime, timezone
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from app.main import build
from app import report
env, store, broker, http, llm = build()
clock = broker.clock()
print("clock:", {k: clock[k] for k in ("is_open", "next_open")})
due = report.report_due(datetime.now(timezone.utc), clock, store.report_sent_for)
print("report due now:", due and {"open_date": str(due["open_date"]), "late": due["late"]})
info = due or {"open_date": datetime.now(timezone.utc).date(), "open_at": datetime.now(timezone.utc), "late": False}
print("-" * 60)
print(report.build_report(store, broker.account(), info, datetime.now(timezone.utc))["body"])

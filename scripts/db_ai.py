import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from dotenv import load_dotenv; load_dotenv(".env", override=True)
from app.store import PostgresStore
s = PostgresStore(os.environ["DATABASE_URL"])
for r in s._q("select created_at, purpose, ok, prompt_tokens p, output_tokens o, thought_tokens t, left(detail,90) d from ai_calls order by id desc limit 12").fetchall():
    print(r["created_at"].strftime("%H:%M"), r["purpose"], "ok" if r["ok"] else "FAIL", r["p"], r["o"], r["t"], r["d"] or "")
print(s._q("select ai_status, count(*) n from news_events group by 1").fetchall())

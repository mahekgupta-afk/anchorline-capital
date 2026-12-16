import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from dotenv import load_dotenv; load_dotenv(".env", override=True)
from app.store import PostgresStore
s = PostgresStore(os.environ["DATABASE_URL"])
for r in s._q("select id, ticker, qty, entry_price, exit_by, status, source, left(headline,70) h, left(reason,110) why, left(url,60) u from positions order by id").fetchall():
    print(r)
print("queued by ticker:", [(r["ticker"], r["n"]) for r in s._q("select p.ticker, count(*) n from proposals p where status='queued' group by 1 order by 2 desc limit 12").fetchall()])
print("rejected reasons:", [(r["gate_detail"][:70] if r["gate_detail"] else None) for r in s._q("select gate_detail from proposals where status='rejected' limit 6").fetchall()])
print("ai calls today:", s.ai_calls_today())

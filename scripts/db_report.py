import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from dotenv import load_dotenv; load_dotenv(".env", override=True)
from app.store import PostgresStore
s = PostgresStore(os.environ["DATABASE_URL"])
print("report_log:")
for r in s._q("select * from report_log order by id desc limit 5").fetchall():
    print({k: (str(v)[:80]) for k, v in r.items()})
print("incidents (recent, grouped):")
for r in s._q("select kind, count(*) n, max(created_at) last, max(left(detail,140)) d from incidents where created_at > now() - interval '30 hours' group by 1 order by 3 desc").fetchall():
    print(r["kind"], r["n"], r["last"].strftime("%d %H:%M"), r["d"])
print("positions:", s._q("select status, count(*) n from positions group by 1").fetchall())
print("proposals:", s._q("select status, count(*) n from proposals group by 1").fetchall())
print("snapshots last:", s._q("select created_at, equity from equity_snapshots order by id desc limit 1").fetchone())

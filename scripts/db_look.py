import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from dotenv import load_dotenv; load_dotenv(".env", override=True)
from app.store import PostgresStore
s = PostgresStore(os.environ["DATABASE_URL"])
print("INCIDENTS")
for r in s._q("select kind, detail, created_at from incidents order by id").fetchall():
    print(" ", r["created_at"].strftime("%H:%M"), r["kind"], "|", r["detail"][:160])
print("PROPOSALS")
for r in s._q("select p.ticker, p.confidence, p.source, p.reason, n.headline, n.url, n.published_at from proposals p join news_events n using(event_id) order by p.id").fetchall():
    print(f"  {r['ticker']} conf={float(r['confidence']):.2f} {r['source']} {r['published_at']:%d %H:%M}Z\n     reason: {r['reason'][:160]}\n     news: {r['headline'][:90]}")

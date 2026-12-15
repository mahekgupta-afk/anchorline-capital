import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from dotenv import load_dotenv; load_dotenv(".env", override=True)
from app.store import PostgresStore
s = PostgresStore(os.environ["DATABASE_URL"])
print(s._q("select status, count(*) n from emails group by 1").fetchall())
for r in s._q("select from_addr, auth_ok, status, left(subject,60) subj, received_at from emails where from_addr = %s or auth_ok order by received_at desc limit 10", ["squad_1@pg27.mesaschool.co"]).fetchall():
    print(r)
print("distinct senders:", [r["from_addr"] for r in s._q("select distinct from_addr from emails order by 1").fetchall()][:12])

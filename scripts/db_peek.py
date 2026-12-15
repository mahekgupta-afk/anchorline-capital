import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from dotenv import load_dotenv; load_dotenv(".env", override=True)
from app.store import PostgresStore
s = PostgresStore(os.environ["DATABASE_URL"])
for t in ("ai_calls", "news_events", "proposals", "positions", "incidents"):
    print(t, s._q(f"select count(*) n from {t}").fetchone()["n"])
print(s._q("select purpose,model,ok,prompt_tokens,output_tokens,thought_tokens,detail from ai_calls order by id desc limit 3").fetchall())
print(s._q("select ai_status, count(*) n from news_events group by 1").fetchall())

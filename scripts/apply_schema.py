"""Apply supabase/schema.sql to DATABASE_URL (idempotent). Prints no secrets."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from dotenv import load_dotenv
load_dotenv(".env", override=True)
import psycopg
with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as c:
    c.execute(open(os.path.join(os.path.dirname(__file__), "..", "supabase", "schema.sql")).read())
    rows = c.execute("select table_name from information_schema.tables where table_schema='public' order by 1").fetchall()
print("tables:", [r[0] for r in rows])

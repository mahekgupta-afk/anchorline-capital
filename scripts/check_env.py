"""Prints OK/FAILED per service. Never prints a secret or a connection string."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from dotenv import load_dotenv
load_dotenv(override=True)

from app.config import Env, UnsafeConfig


def run(name, fn):
    try:
        print(f"{name}: OK {fn() or ''}".rstrip())
    except Exception as e:
        print(f"{name}: FAILED ({type(e).__name__})")


def alpaca():
    from app.alpaca import AlpacaClient
    a = AlpacaClient(Env.load()).account()
    return f"(paper account, status {a.get('status')}, cash ${float(a['cash']):,.0f})"


def db():
    from app.store import PostgresStore
    s = PostgresStore(Env.load().database_url)
    n = s.conn.execute("select count(*) as n from positions").fetchone()["n"]
    return f"(positions table reachable, {n} rows)"


def gemini():
    import httpx
    k = os.environ.get("GEMINI_API_KEY", "")
    if not k:
        raise RuntimeError("not set")
    r = httpx.get("https://generativelanguage.googleapis.com/v1beta/models",
                  headers={"x-goog-api-key": k}, timeout=15)
    r.raise_for_status()


try:
    Env.load()
    print("paper-only guard: OK")
except UnsafeConfig as e:
    print("paper-only guard: FAILED", e); sys.exit(1)
run("alpaca", alpaca)
run("database", db)
if os.environ.get("GEMINI_API_KEY"):
    run("gemini", gemini)
else:
    print("gemini: not set yet")

import os, sys, httpx
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from dotenv import load_dotenv; load_dotenv(".env", override=True)
from app.config import Env
from app.store import MemoryStore
env = Env.load(); s = MemoryStore(); h = httpx.Client(timeout=20)
print(__import__("app.news", fromlist=["x"]).collect(env, h, 48, s))
for n in list(s.news.values())[:6]:
    print(n["kind"], n["source"], n["symbols"], n["published_at"].isoformat()[:16], n["headline"][:70])
print("incidents:", s.incidents)
from app.news import link_works
alp = [n for n in s.news.values() if n["kind"] == "news"][:4]
print("links:", [link_works(h, n["url"]) for n in alp])

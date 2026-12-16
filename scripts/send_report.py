"""Sends the daily report if it is due. Run by the free GitHub Actions job (hosts that block outbound mail
cannot send it). Needs only the database, Alpaca (read-only) and Gmail settings, no AI key. Idempotent:
the report log in the database prevents a second report for the same session."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
try:
    from dotenv import load_dotenv; load_dotenv(".env")
except ImportError:
    pass
from app.config import Env
from app.alpaca import AlpacaClient
from app.store import PostgresStore
from app.report import send_if_due

env = Env.load()                      # refuses to run unless the paper URL is set
store = PostgresStore(env.database_url)
broker = AlpacaClient(env)
if not (env.gmail_address and env.gmail_app_password):
    sys.exit("GMAIL_ADDRESS / GMAIL_APP_PASSWORD not set")
result = send_if_due(env, store, broker)
print(result)
sys.exit(1 if result.startswith("send failed") else 0)

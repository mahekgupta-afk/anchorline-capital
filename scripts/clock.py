import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from dotenv import load_dotenv; load_dotenv(".env", override=True)
from app.config import Env; from app.alpaca import AlpacaClient
c = AlpacaClient(Env.load()).clock(); print(c)

"""Run exactly one cycle against the real paper account and print the report."""
import os, sys, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from app.main import build
from app.engine import run_cycle
ctx = build()
print(json.dumps(run_cycle(*ctx), indent=1, default=str))

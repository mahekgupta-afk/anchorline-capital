"""Vercel entry point: exposes the same FastAPI app. The scheduler is not started on Vercel;
an external pinger calls /api/cycle every 5 minutes instead."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.main import app  # noqa: E402,F401

"""Vercel entry point (FastAPI preset): exposes the same app. The scheduler is not started on Vercel;
an external pinger calls /api/cycle every 5 minutes instead."""
from app.main import app  # noqa: F401

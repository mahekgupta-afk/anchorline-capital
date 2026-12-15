"""FastAPI service + scheduler. Run: uvicorn app.main:app --host 0.0.0.0 --port $PORT"""
from __future__ import annotations

import logging
import os
import threading
from contextlib import asynccontextmanager
from datetime import datetime, timezone

import httpx
from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse

from .alpaca import AlpacaClient
from .config import Env
from .engine import run_cycle
from .llm import Gemini, AIUnavailable
from .store import PostgresStore

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("anchorline")
state = {"last": None, "last_error": None, "cycles": 0}
_lock = threading.Lock()


def build():
    try:
        from dotenv import load_dotenv
        load_dotenv(".env")
    except ImportError:
        pass
    env = Env.load()                       # refuses to start unless the paper URL is set
    store = PostgresStore(env.database_url)
    broker = AlpacaClient(env)
    http = httpx.Client(timeout=20)
    try:
        llm = Gemini(env, store)
    except AIUnavailable:
        llm = None
    return env, store, broker, http, llm


def cycle(ctx):
    if not _lock.acquire(blocking=False):
        return                              # previous cycle still running
    try:
        env, store, broker, http, llm = ctx
        state["last"] = run_cycle(env, store, broker, http, llm)
        state["last_error"] = None
        state["cycles"] += 1
        log.info("cycle: %s", state["last"])
    except Exception as e:                   # never kill the scheduler
        state["last_error"] = f"{type(e).__name__}: {str(e)[:150]}"
        log.exception("cycle failed")
    finally:
        _lock.release()


@asynccontextmanager
async def lifespan(app: FastAPI):
    ctx = build()
    app.state.ctx = ctx
    sched = BackgroundScheduler(timezone="UTC")
    every = int(os.environ.get("CYCLE_MINUTES", "5"))
    sched.add_job(cycle, "interval", minutes=every, args=[ctx], next_run_time=datetime.now(timezone.utc),
                  max_instances=1, coalesce=True, id="cycle")
    sched.start()
    yield
    sched.shutdown(wait=False)


app = FastAPI(title="Anchorline Capital", lifespan=lifespan)


@app.get("/healthz")
def healthz():
    return {"ok": True, "cycles": state["cycles"], "last_error": state["last_error"]}


@app.get("/status")
def status():
    return state


from . import dashboard as dash  # noqa: E402


def _view(request: Request, renderer):
    env, store, broker, http, llm = request.app.state.ctx
    try:
        return HTMLResponse(renderer(dash.gather(store, broker)))
    except Exception as e:                                   # never show internals
        log.exception("dashboard failed")
        return HTMLResponse("<h1>Dashboard temporarily unavailable</h1><p>Please refresh in a minute.</p>", status_code=503)


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse("/karthik")


@app.get("/karthik", response_class=HTMLResponse)
def karthik(request: Request):
    return _view(request, dash.render_karthik)


@app.get("/family", response_class=HTMLResponse)
def family(request: Request):
    return _view(request, dash.render_family)


@app.get("/anand", response_class=HTMLResponse)
def anand(request: Request):
    return _view(request, dash.render_anand)


@app.get("/api/summary")
def api_summary(request: Request):
    env, store, broker, http, llm = request.app.state.ctx
    return JSONResponse(dash.summary_json(dash.gather(store, broker)))


import pathlib  # noqa: E402
from fastapi import HTTPException  # noqa: E402
from fastapi.responses import FileResponse  # noqa: E402

_STATIC = pathlib.Path(__file__).parent / "static"
_ALLOWED = {"inter.woff2": "font/woff2", "ring.js": "application/javascript", "LICENSES.txt": "text/plain"}


@app.get("/static/{name}", include_in_schema=False)
def static_file(name: str):
    if name not in _ALLOWED:
        raise HTTPException(404)
    return FileResponse(_STATIC / name, media_type=_ALLOWED[name], headers={"Cache-Control": "public, max-age=86400"})

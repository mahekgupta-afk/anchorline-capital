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


LEASE_SECONDS = 240          # shared across every runner (Render and Vercel): at most one cycle per ~4 minutes


def serverless() -> bool:
    return bool(os.environ.get("VERCEL")) or os.environ.get("RUN_SCHEDULER", "on").lower() in ("off", "0", "false")


def cycle(ctx):
    """One trading cycle, guarded by a process lock and a database lease so two runners never overlap."""
    env, store, broker, http, llm = ctx
    if not _lock.acquire(blocking=False):
        return {"ran": False, "why": "a cycle is already running in this process"}
    try:
        if not store.acquire_cycle_lease(LEASE_SECONDS):
            return {"ran": False, "why": "another cycle ran in the last few minutes"}
        try:
            rep = run_cycle(env, store, broker, http, llm)
            state["last"], state["last_error"] = rep, None
            state["cycles"] += 1
            store.save_cycle(rep)
            log.info("cycle: %s", rep)
            return {"ran": True, "report": rep}
        except Exception as e:                   # never kill the scheduler
            msg = f"{type(e).__name__}: {str(e)[:150]}"
            state["last_error"] = msg
            log.exception("cycle failed")
            try:
                store.save_cycle(None, msg)
            except Exception:
                pass
            return {"ran": True, "error": msg}
    finally:
        _lock.release()


_ctx_cache = {}


def _ctx(request=None):
    c = getattr(getattr(request, "app", None), "state", None) and getattr(request.app.state, "ctx", None)
    if c:
        return c
    if "ctx" not in _ctx_cache:                  # serverless: build once per warm instance
        _ctx_cache["ctx"] = build()
    return _ctx_cache["ctx"]


@asynccontextmanager
async def lifespan(app: FastAPI):
    if serverless():                             # a pinger or cron calls /api/cycle instead
        yield
        return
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
def healthz(request: Request):
    try:
        store = _ctx(request)[1]
        last = store.last_cycle()
        return {"ok": True, "cycles": store.cycle_count(), "last_error": (last or {}).get("error")}
    except Exception as e:
        return {"ok": True, "cycles": None, "last_error": f"{type(e).__name__}"}


@app.get("/status")
def status(request: Request):
    store = _ctx(request)[1]
    last = store.last_cycle()
    return {"last": (last or {}).get("report"), "last_error": (last or {}).get("error"), "cycles": store.cycle_count()}


@app.api_route("/api/cycle", methods=["GET", "POST", "HEAD"], include_in_schema=False)
def api_cycle(request: Request):
    """Run one cycle. Safe to call from anywhere: a shared lease allows at most one run per ~4 minutes."""
    out = cycle(_ctx(request))
    return JSONResponse({k: (v if k != "report" else {"at": v.get("at"), "healthy": v.get("healthy")}) for k, v in out.items()})


@app.get("/api/netcheck", include_in_schema=False)
def netcheck():
    """Connection-only check (no login, no mail sent): can this host reach Gmail's mail servers?"""
    import socket
    out = {}
    for host, port in (("smtp.gmail.com", 465), ("smtp.gmail.com", 587), ("imap.gmail.com", 993)):
        try:
            socket.create_connection((host, port), timeout=8).close()
            out[f"{host}:{port}"] = "reachable"
        except Exception as e:
            out[f"{host}:{port}"] = f"blocked ({type(e).__name__})"
    return out


from . import dashboard as dash  # noqa: E402


def _view(request: Request, renderer):
    env, store, broker, http, llm = _ctx(request)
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
    env, store, broker, http, llm = _ctx(request)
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

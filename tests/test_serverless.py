import app.main as m
from app.store import MemoryStore
from fastapi.testclient import TestClient


def fake_ctx():
    return (None, MemoryStore(), None, None, None)


def setup(monkeypatch, runs):
    monkeypatch.setenv("VERCEL", "1")
    m._ctx_cache.clear()
    ctx = fake_ctx()
    monkeypatch.setattr(m, "build", lambda: ctx)
    monkeypatch.setattr(m, "run_cycle", lambda *a, **k: runs.append(1) or {"at": "t", "healthy": True, "orders": "x"})
    return ctx


def test_vercel_does_not_start_scheduler_and_cycle_runs_once_per_lease(monkeypatch):
    runs = []
    setup(monkeypatch, runs)
    with TestClient(m.app) as c:
        r1 = c.get("/api/cycle").json()
        r2 = c.get("/api/cycle").json()          # inside the lease: skipped, never a second trading cycle
        assert r1["ran"] is True and r2["ran"] is False and len(runs) == 1
        st = c.get("/status").json()
        assert st["cycles"] == 1 and st["last"]["healthy"] is True
        assert c.get("/healthz").json()["ok"] is True
        assert c.head("/api/cycle").status_code == 200


def test_cycle_error_is_recorded_not_raised(monkeypatch):
    setup(monkeypatch, [])
    def boom(*a, **k): raise RuntimeError("broker down")
    monkeypatch.setattr(m, "run_cycle", boom)
    with TestClient(m.app) as c:
        out = c.get("/api/cycle").json()
        assert out["ran"] is True and "broker down" in out["error"]
        assert "broker down" in c.get("/status").json()["last_error"]


def test_serverless_flag(monkeypatch):
    monkeypatch.delenv("VERCEL", raising=False); monkeypatch.delenv("RUN_SCHEDULER", raising=False)
    assert m.serverless() is False
    monkeypatch.setenv("RUN_SCHEDULER", "off"); assert m.serverless() is True

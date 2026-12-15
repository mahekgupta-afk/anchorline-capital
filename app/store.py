"""Storage. `MemoryStore` for tests, `PostgresStore` (Neon) in production.

Both expose the same methods; the engine only uses these.
"""
from __future__ import annotations

import itertools
import json
from dataclasses import asdict
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional

from .rules_config import RuleSettings


def settings_to_json(s: RuleSettings) -> str:
    return json.dumps(asdict(s), default=lambda o: o.isoformat())


def settings_from_json(d: Dict[str, Any]) -> RuleSettings:
    d = dict(d)
    for k in ("final_close_date", "last_buy_date"):
        if isinstance(d.get(k), str):
            d[k] = date.fromisoformat(d[k][:10])
    return RuleSettings(**d)


def _now() -> datetime:
    return datetime.now(timezone.utc)


class MemoryStore:
    def __init__(self) -> None:
        self.positions: Dict[int, Dict[str, Any]] = {}
        self.trades: List[Dict[str, Any]] = []
        self.incidents: List[Dict[str, Any]] = []
        self.news: Dict[str, Dict[str, Any]] = {}
        self.proposals: Dict[int, Dict[str, Any]] = {}
        self.ai_calls: List[Dict[str, Any]] = []
        self.trust: Dict[str, float] = {}
        self.settings: List[RuleSettings] = []
        self._ids = itertools.count(1)

    # --- positions
    def add_position(self, row):
        row = dict(row, id=next(self._ids))
        row.setdefault("status", "open")
        self.positions[row["id"]] = row
        return dict(row)

    def positions_by_status(self, status):
        return [dict(p) for p in self.positions.values() if p["status"] == status]

    def open_positions(self):
        return self.positions_by_status("open")

    def update_position(self, pid, **f):
        self.positions[pid].update(f)

    def close_position(self, pid, **f):
        self.positions[pid].update(f, status="closed")

    def delete_position(self, pid):
        self.positions.pop(pid, None)

    def traded_event_ids(self):
        return {p["event_id"] for p in self.positions.values()}

    # --- logs
    def log_trade(self, row):
        self.trades.append(row)

    def log_incident(self, kind, detail):
        self.incidents.append({"kind": kind, "detail": detail})

    # --- news / proposals
    def save_news(self, item) -> bool:
        if item["event_id"] in self.news:
            return False
        self.news[item["event_id"]] = dict(item, ai_status="new")
        return True

    def macro_items(self):
        return [dict(n) for n in self.news.values() if n["kind"] == "macro"]

    def news_by_status(self, status):
        return [dict(n) for n in self.news.values() if n["ai_status"] == status]

    def set_news_status(self, event_id, status):
        self.news[event_id]["ai_status"] = status

    def add_proposal(self, row):
        row = dict(row, id=next(self._ids), status="queued")
        self.proposals[row["id"]] = row
        return dict(row)

    def queued_proposals(self):
        return [dict(p) for p in self.proposals.values() if p["status"] == "queued"]

    def update_proposal(self, pid, **f):
        self.proposals[pid].update(f)

    # --- AI cost, trust, settings
    def log_ai_call(self, row):
        self.ai_calls.append(dict(row, created_at=_now()))

    def ai_calls_today(self) -> int:
        d = _now().date()
        return sum(1 for c in self.ai_calls if c["created_at"].date() == d)

    def get_trust(self, source) -> float:
        return self.trust.get(source, 1.0)

    def latest_settings(self) -> Optional[RuleSettings]:
        return self.settings[-1] if self.settings else None

    def save_settings(self, s, source_email=None):
        self.settings.append(s)


class PostgresStore:
    """Direct Postgres (Neon). Tables are defined in supabase/schema.sql."""

    def __init__(self, dsn: str):
        if not dsn:
            raise RuntimeError("DATABASE_URL not set")
        import psycopg
        from psycopg.rows import dict_row
        self._psycopg = psycopg
        self._dsn = dsn
        self._row = dict_row
        self.conn = self._connect()

    def _connect(self):
        return self._psycopg.connect(self._dsn, autocommit=True, row_factory=self._row)

    def _q(self, sql: str, params=None):
        try:
            return self.conn.execute(sql, params)
        except self._psycopg.OperationalError:  # Neon scales to zero: reconnect once
            self.conn = self._connect()
            return self.conn.execute(sql, params)

    def _ins(self, table, row):
        cols = list(row)
        sql = f"insert into {table} ({', '.join(cols)}) values ({', '.join(['%s'] * len(cols))}) returning *"
        return self._q(sql, [row[c] for c in cols]).fetchone()

    def _upd(self, table, pid, f):
        sets = ", ".join(f"{k}=%s" for k in f)
        self._q(f"update {table} set {sets} where id=%s", [*f.values(), pid])

    # positions
    def add_position(self, row):
        return self._ins("positions", dict({"status": "open"}, **row))

    def positions_by_status(self, status):
        return self._q("select * from positions where status=%s order by id", [status]).fetchall()

    def open_positions(self):
        return self.positions_by_status("open")

    def update_position(self, pid, **f):
        self._upd("positions", pid, f)

    def close_position(self, pid, **f):
        self._upd("positions", pid, dict(f, status="closed"))

    def delete_position(self, pid):
        self._q("delete from positions where id=%s", [pid])

    def traded_event_ids(self):
        return {r["event_id"] for r in self._q("select event_id from positions").fetchall()}

    def log_trade(self, row):
        self._ins("trades", row)

    def log_incident(self, kind, detail):
        self._ins("incidents", {"kind": kind, "detail": detail})

    # news / proposals
    def save_news(self, item) -> bool:
        r = self._q(
            "insert into news_events (event_id,kind,source,url,headline,summary,symbols,published_at) "
            "values (%s,%s,%s,%s,%s,%s,%s,%s) on conflict (event_id) do nothing returning event_id",
            [item["event_id"], item["kind"], item["source"], item["url"], item["headline"],
             item.get("summary"), item.get("symbols", []), item["published_at"]]).fetchone()
        return r is not None

    def macro_items(self):
        return self._q("select * from news_events where kind='macro' order by published_at desc limit 5").fetchall()

    def news_by_status(self, status):
        return self._q("select * from news_events where ai_status=%s order by published_at desc", [status]).fetchall()

    def set_news_status(self, event_id, status):
        self._q("update news_events set ai_status=%s where event_id=%s", [status, event_id])

    def add_proposal(self, row):
        return self._ins("proposals", row)

    def queued_proposals(self):
        return self._q("select * from proposals where status='queued' order by id").fetchall()

    def update_proposal(self, pid, **f):
        self._upd("proposals", pid, dict(f, updated_at=_now()))

    # AI cost, trust, settings
    def log_ai_call(self, row):
        self._ins("ai_calls", row)

    def ai_calls_today(self) -> int:
        return self._q("select count(*) n from ai_calls where created_at >= date_trunc('day', now())").fetchone()["n"]

    def get_trust(self, source) -> float:
        r = self._q("select trust from source_trust where source=%s", [source]).fetchone()
        return float(r["trust"]) if r else 1.0

    def latest_settings(self):
        r = self._q("select settings from rule_settings order by version desc limit 1").fetchone()
        return settings_from_json(r["settings"]) if r else None

    def save_settings(self, s, source_email=None):
        self._q("insert into rule_settings (version, settings, source_email) values (%s,%s::jsonb,%s) "
                "on conflict (version) do nothing", [s.version, settings_to_json(s), source_email])

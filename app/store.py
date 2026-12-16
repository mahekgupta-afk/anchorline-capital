"""Storage. `MemoryStore` for tests, `PostgresStore` (Neon) in production.

Both expose the same methods; the engine only uses these.
"""
from __future__ import annotations

import itertools
import json
from dataclasses import asdict
from datetime import timedelta, date, datetime, timezone
from typing import Any, Dict, List, Optional

from .rules_config import RuleSettings


def settings_to_json(s: RuleSettings) -> str:
    return json.dumps(asdict(s), default=lambda o: o.isoformat())


def settings_from_json(d: Dict[str, Any]) -> RuleSettings:
    d = dict(d)
    for k in ("final_close_date", "last_buy_date"):
        if isinstance(d.get(k), str):
            d[k] = date.fromisoformat(d[k][:10])
    d["blocked_tickers"] = tuple(d.get("blocked_tickers") or ())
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
        self.trust_rows: List[Dict[str, Any]] = []
        self.cycles: List[Dict[str, Any]] = []
        self.settings: List[RuleSettings] = []
        self.mails: Dict[str, Dict[str, Any]] = {}
        self.reports: List[Dict[str, Any]] = []
        self.snaps: List[Dict[str, Any]] = []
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

    # --- Phase 3: reports, email log
    def all_positions(self):
        return [dict(p) for p in self.positions.values()]

    def proposals_since(self, ts):
        return [dict(p) for p in self.proposals.values() if p.get("created_at") is None or ts is None or p["created_at"] >= ts]

    def trades_since(self, ts):
        return [dict(t) for t in self.trades if ts is None or t.get("created_at") is None or t["created_at"] >= ts]

    def incidents_since(self, ts):
        return [dict(i) for i in self.incidents]

    def ai_cost(self, since=None):
        rows = [c for c in self.ai_calls if since is None or c["created_at"] >= since]
        return {"calls": len(rows), "cost": sum(float(c.get("cost_usd") or 0) for c in rows),
                "tokens": sum((c.get("prompt_tokens") or 0) + (c.get("output_tokens") or 0) + (c.get("thought_tokens") or 0) for c in rows)}

    def mail_seen(self, message_id):
        return message_id in self.mails

    def save_mail(self, row):
        self.mails[row["message_id"]] = dict(row, reported=False)

    def unreported_mails(self):
        return [dict(m) for m in self.mails.values() if not m["reported"]]

    def mark_mails_reported(self, ids):
        for i in ids:
            self.mails[i]["reported"] = True

    def report_sent_for(self, open_date):
        return any(r["open_date"] == open_date and r["sent_ok"] for r in self.reports)

    def last_report_time(self):
        ok = [r["created_at"] for r in self.reports if r["sent_ok"]]
        return max(ok) if ok else None

    def save_report(self, row):
        self.reports.append(dict(row, created_at=_now()))

    # --- Phase 4: dashboard data
    def save_snapshot(self, equity, cash):
        self.snaps.append({"equity": float(equity), "cash": float(cash), "created_at": _now()})

    def snapshots(self, limit=800):
        return list(self.snaps)[-limit:]

    def ai_cost_by_day(self):
        days = {}
        for c in self.ai_calls:
            d = c["created_at"].date()
            x = days.setdefault(d, {"day": d, "calls": 0, "failed": 0, "tokens": 0, "cost": 0.0})
            x["calls"] += 1
            x["failed"] += 0 if c.get("ok") else 1
            x["tokens"] += (c.get("prompt_tokens") or 0) + (c.get("output_tokens") or 0) + (c.get("thought_tokens") or 0)
            x["cost"] += float(c.get("cost_usd") or 0)
        return [days[k] for k in sorted(days)]

    def recent_mails(self, limit=20):
        return [dict(m) for m in list(self.mails.values())[-limit:]]

    def mail_counts(self):
        ms = list(self.mails.values())
        return {"verified": sum(1 for m in ms if m.get("auth_ok")), "other": sum(1 for m in ms if not m.get("auth_ok"))}

    def all_trust(self):
        return dict(self.trust)

    def settings_history(self):
        return list(self.settings)

    # --- Phase 5: trust learning
    def set_trust(self, source, value):
        self.trust[source] = float(value)

    def log_trust(self, row):
        self.trust_rows.append(dict(row, created_at=_now()))

    def trust_logged(self, position_id) -> bool:
        return any(r["position_id"] == position_id for r in self.trust_rows)

    def trust_log(self, limit=30):
        return list(reversed(self.trust_rows))[:limit]

    # --- serverless: shared cycle lease and cycle log
    def acquire_cycle_lease(self, seconds) -> bool:
        now = _now()
        if getattr(self, "_lease_until", None) and self._lease_until > now:
            return False
        self._lease_until = now + timedelta(seconds=seconds)
        return True

    def save_cycle(self, report, error=None):
        self.cycles.append({"at": _now(), "report": report, "error": error})

    def last_cycle(self):
        return dict(self.cycles[-1]) if self.cycles else None

    def cycle_count(self) -> int:
        return len(self.cycles)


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

    # Phase 3: reports, email log
    def all_positions(self):
        return self._q("select * from positions order by id").fetchall()

    def proposals_since(self, ts):
        return self._q("select * from proposals where (%s::timestamptz is null or created_at >= %s) order by id", [ts, ts]).fetchall()

    def trades_since(self, ts):
        return self._q("select * from trades where (%s::timestamptz is null or created_at >= %s) order by id", [ts, ts]).fetchall()

    def incidents_since(self, ts):
        return self._q("select * from incidents where (%s::timestamptz is null or created_at >= %s) order by id", [ts, ts]).fetchall()

    def ai_cost(self, since=None):
        r = self._q("select count(*) n, coalesce(sum(cost_usd),0) c, coalesce(sum(coalesce(prompt_tokens,0)+coalesce(output_tokens,0)+coalesce(thought_tokens,0)),0) t "
                    "from ai_calls where (%s::timestamptz is null or created_at >= %s)", [since, since]).fetchone()
        return {"calls": r["n"], "cost": float(r["c"]), "tokens": int(r["t"])}

    def mail_seen(self, message_id):
        return self._q("select 1 from emails where message_id=%s", [message_id]).fetchone() is not None

    def save_mail(self, row):
        import json
        row = dict(row, applied=json.dumps(row.get("applied"), default=str) if row.get("applied") is not None else None)
        cols = list(row)
        self._q(f"insert into emails ({', '.join(cols)}) values ({', '.join(['%s'] * len(cols))}) on conflict (message_id) do nothing",
                [row[c] for c in cols])

    def unreported_mails(self):
        return self._q("select * from emails where not reported order by created_at").fetchall()

    def mark_mails_reported(self, ids):
        if ids:
            self._q("update emails set reported=true where message_id = any(%s)", [list(ids)])

    def report_sent_for(self, open_date):
        return self._q("select 1 from report_log where open_date=%s and sent_ok", [open_date]).fetchone() is not None

    def last_report_time(self):
        r = self._q("select max(created_at) m from report_log where sent_ok").fetchone()
        return r["m"]

    def save_report(self, row):
        self._q("insert into report_log (open_date, kind, subject, body, sent_ok, detail) values (%s,%s,%s,%s,%s,%s) "
                "on conflict (open_date) do update set subject=excluded.subject, body=excluded.body, "
                "sent_ok=excluded.sent_ok, detail=excluded.detail, created_at=now()",
                [row["open_date"], row.get("kind", "daily"), row["subject"], row["body"], row["sent_ok"], row.get("detail")])

    # Phase 4: dashboard data
    def save_snapshot(self, equity, cash):
        self._q("insert into equity_snapshots (equity, cash) values (%s,%s)", [equity, cash])

    def snapshots(self, limit=800):
        rows = self._q("select equity, cash, created_at from equity_snapshots order by id desc limit %s", [limit]).fetchall()
        return [{"equity": float(r["equity"]), "cash": float(r["cash"]), "created_at": r["created_at"]} for r in reversed(rows)]

    def ai_cost_by_day(self):
        rows = self._q("select (created_at at time zone 'UTC')::date d, count(*) n, count(*) filter (where not ok) f, "
                       "coalesce(sum(coalesce(prompt_tokens,0)+coalesce(output_tokens,0)+coalesce(thought_tokens,0)),0) t, "
                       "coalesce(sum(cost_usd),0) c from ai_calls group by 1 order by 1").fetchall()
        return [{"day": r["d"], "calls": r["n"], "failed": r["f"], "tokens": int(r["t"]), "cost": float(r["c"])} for r in rows]

    def recent_mails(self, limit=20):
        return self._q("select message_id, from_addr, auth_ok, status, applied, note, received_at from emails order by created_at desc limit %s", [limit]).fetchall()

    def mail_counts(self):
        r = self._q("select count(*) filter (where auth_ok) v, count(*) filter (where not auth_ok) o from emails").fetchone()
        return {"verified": r["v"], "other": r["o"]}

    def all_trust(self):
        return {r["source"]: float(r["trust"]) for r in self._q("select source, trust from source_trust order by source").fetchall()}

    def settings_history(self):
        return [settings_from_json(r["settings"]) for r in self._q("select settings from rule_settings order by version").fetchall()]

    # Phase 5: trust learning
    def set_trust(self, source, value):
        self._q("insert into source_trust (source, trust) values (%s,%s) on conflict (source) do update "
                "set trust=excluded.trust, updated_at=now()", [source, value])

    def log_trust(self, row):
        self._q("insert into trust_log (position_id, source, old_trust, new_trust, ret_pct, note) values (%s,%s,%s,%s,%s,%s) "
                "on conflict (position_id) do nothing",
                [row["position_id"], row["source"], row["old_trust"], row["new_trust"], row["ret_pct"], row["note"]])

    def trust_logged(self, position_id) -> bool:
        return self._q("select 1 from trust_log where position_id=%s", [position_id]).fetchone() is not None

    def trust_log(self, limit=30):
        return self._q("select source, old_trust, new_trust, ret_pct, note, created_at from trust_log order by id desc limit %s", [limit]).fetchall()

    # serverless: shared cycle lease (works across Render and Vercel) and cycle log
    def acquire_cycle_lease(self, seconds) -> bool:
        r = self._q("update cycle_lock set locked_until = now() + make_interval(secs => %s) "
                    "where id = 1 and locked_until < now() returning id", [seconds]).fetchone()
        return r is not None

    def save_cycle(self, report, error=None):
        import json
        self._q("insert into cycle_log (report, error) values (%s::jsonb, %s)", [json.dumps(report, default=str), error])
        self._q("delete from cycle_log where at < now() - interval '4 days'")

    def last_cycle(self):
        r = self._q("select at, report, error from cycle_log order by id desc limit 1").fetchone()
        return dict(r) if r else None

    def cycle_count(self) -> int:
        return int(self._q("select count(*) n from cycle_log").fetchone()["n"])

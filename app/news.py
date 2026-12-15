"""Public news intake: Alpaca news, SEC EDGAR 8-K filings, Fed press releases.

Every item is normalised to a dict with a stable `event_id` so repeats are dropped.
Fed items are macro context only (no ticker), never traded on their own.
"""
from __future__ import annotations

import hashlib
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Dict, List, Optional

import httpx

from .config import Env

ATOM = "{http://www.w3.org/2005/Atom}"


def make_id(kind: str, key: str) -> str:
    return f"{kind}:" + hashlib.sha1(key.encode()).hexdigest()[:16]


def _dt(s: str) -> datetime:
    s = re.sub(r"(\.\d{6})\d+", r"\1", s.strip())
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        d = parsedate_to_datetime(s)
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _clean(t: Optional[str], n: int = 500) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t or "")).strip()[:n]


def fetch_alpaca_news(env: Env, http: httpx.Client, since: datetime, limit: int = 50) -> List[Dict[str, Any]]:
    r = http.get(f"{env.alpaca_data_url}/v1beta1/news",
                 headers={"APCA-API-KEY-ID": env.alpaca_key_id, "APCA-API-SECRET-KEY": env.alpaca_secret_key},
                 params={"start": since.isoformat(), "limit": limit, "sort": "desc", "include_content": "false"})
    r.raise_for_status()
    out = []
    for n in r.json().get("news", []):
        syms = [s for s in n.get("symbols", []) if re.fullmatch(r"[A-Z]{1,5}", s)]
        if not n.get("url") or not syms or len(syms) > 3:   # skip market-wide roundups
            continue
        out.append({"event_id": make_id("alpaca", str(n["id"])), "kind": "news",
                    "source": f"alpaca:{(n.get('source') or 'unknown').lower()}",
                    "url": n["url"], "headline": _clean(n.get("headline"), 300),
                    "summary": _clean(n.get("summary")), "symbols": syms,
                    "published_at": _dt(n["created_at"])})
    return out


class EdgarTickers:
    """CIK -> ticker map from SEC (cached for 12h)."""

    def __init__(self) -> None:
        self.map: Dict[int, str] = {}
        self.at = 0.0

    def get(self, env: Env, http: httpx.Client) -> Dict[int, str]:
        if not self.map or time.time() - self.at > 43200:
            r = http.get("https://www.sec.gov/files/company_tickers.json", headers=sec_headers(env))
            r.raise_for_status()
            self.map = {int(v["cik_str"]): v["ticker"] for v in r.json().values()}
            self.at = time.time()
        return self.map


def sec_headers(env: Env) -> Dict[str, str]:
    return {"User-Agent": f"Anchorline Capital pilot {env.sec_contact_email}", "Accept-Encoding": "gzip"}


_edgar = EdgarTickers()


def fetch_edgar_8k(env: Env, http: httpx.Client, since: datetime) -> List[Dict[str, Any]]:
    if not env.sec_contact_email:
        return []                                  # SEC requires a contact; skip until set
    tick = _edgar.get(env, http)
    time.sleep(0.2)                                # stay far under 10 requests/second
    r = http.get("https://www.sec.gov/cgi-bin/browse-edgar", headers=sec_headers(env),
                 params={"action": "getcurrent", "type": "8-K", "count": "60", "output": "atom"})
    r.raise_for_status()
    out = []
    for e in ET.fromstring(r.content).findall(f"{ATOM}entry"):
        title = (e.findtext(f"{ATOM}title") or "")
        m = re.search(r"\((\d{10})\)", title)
        link = e.find(f"{ATOM}link")
        if not m or link is None:
            continue
        t = tick.get(int(m.group(1)))
        ts = _dt(e.findtext(f"{ATOM}updated") or "")
        if not t or ts < since:
            continue
        url = link.get("href")
        out.append({"event_id": make_id("sec", url), "kind": "filing", "source": "sec:8-K", "url": url,
                    "headline": _clean(title, 300), "summary": _clean(e.findtext(f"{ATOM}summary")),
                    "symbols": [t], "published_at": ts})
    return out


def fetch_fed(http: httpx.Client, since: datetime) -> List[Dict[str, Any]]:
    r = http.get("https://www.federalreserve.gov/feeds/press_all.xml",
                 headers={"User-Agent": "Mozilla/5.0 (compatible; AnchorlineBot/1.0)"})
    r.raise_for_status()
    out = []
    for it in ET.fromstring(r.content).iter("item"):
        ts = _dt(it.findtext("pubDate") or "")
        if ts < since:
            continue
        url = it.findtext("link") or ""
        out.append({"event_id": make_id("fed", url), "kind": "macro", "source": "fed:press",
                    "url": url, "headline": _clean(it.findtext("title"), 300),
                    "summary": _clean(it.findtext("description")), "symbols": [], "published_at": ts})
    return out


def collect(env: Env, http: httpx.Client, hours: float, store) -> Dict[str, int]:
    """Fetch all sources, store new items. One source failing never stops the others."""
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    counts = {"new": 0, "seen": 0, "errors": 0}
    for name, fn in (("alpaca", lambda: fetch_alpaca_news(env, http, since)),
                     ("edgar", lambda: fetch_edgar_8k(env, http, since)),
                     ("fed", lambda: fetch_fed(http, since))):
        try:
            for it in fn():
                if store.save_news(it):
                    counts["new"] += 1
                    if it["kind"] == "macro":
                        store.set_news_status(it["event_id"], "skipped")  # context only
                else:
                    counts["seen"] += 1
        except Exception as e:
            counts["errors"] += 1
            store.log_incident("intake_failed", f"{name}: {type(e).__name__}: {str(e)[:150]}")
    return counts


def link_works(http: httpx.Client, url: str) -> bool:
    """Real HTTP check that the news link opens (2xx/3xx after redirects)."""
    ua = {"User-Agent": "Mozilla/5.0 (compatible; AnchorlineBot/1.0)"}
    for method in ("HEAD", "GET"):
        try:
            r = http.request(method, url, headers=ua, follow_redirects=True, timeout=10)
            if r.status_code < 400:
                return True
        except httpx.HTTPError:
            continue
    return False

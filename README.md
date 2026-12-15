# Anchorline Capital

An AI-assisted **paper-trading** system for US stocks. It uses an Alpaca *paper* account (pretend money, $100,000) and runs unattended: it reads news, asks an AI model for ideas, and lets plain code decide whether each idea is allowed. Practice only; nothing here is investment advice.

- **Live dashboard:** https://anchorline-capital.onrender.com (`/karthik`, `/family`, `/anand`; no login)
- **Health check:** `/healthz`, **status:** `/status`

## The idea in one paragraph
The AI only **proposes**. A deterministic **rule gate** (`app/gate.py`) decides. Every buy needs a working news link, a tradable US-listed asset that matches the story, an open market, room under the 10% per-stock limit, enough cash (no margin, no shorts) and a saved reason. Every position is sold by the close of trading day 3 (buy day = day 1) and everything is closed before the 18 Dec 2026 close. Exits run first in every cycle and do not depend on the AI, news or email.

## Architecture
```
news (Alpaca, SEC 8-K, Fed) -> store -> AI proposes (Gemini) -> proposal queue
                                                           |
exits + reconcile -> health check -> rule email -> intake -> RULE GATE -> Alpaca paper orders -> daily report
(every 5 minutes, one scheduler inside a FastAPI web service)
```
| Piece | File |
|---|---|
| Paper-only guard, env config | `app/config.py` |
| Rule values and safe bounds | `app/rules_config.py` |
| Rule gate, sizing, trims | `app/gate.py` |
| Trading-day calendar, exit deadline | `app/calendar.py` |
| Exits, health check | `app/exits.py` |
| Alpaca client | `app/alpaca.py` |
| News intake, link check | `app/news.py` |
| AI client (fallback model, cost log) | `app/llm.py`, `app/proposer.py` |
| Cycle orchestration, order reconcile | `app/engine.py` |
| Daily report email | `app/report.py`, `app/mailer.py` |
| Rule-change email (SPF/DKIM check) | `app/rulemail.py` |
| Source-trust learning | `app/learning.py` |
| Dashboards | `app/dashboard.py`, `app/main.py` |
| Storage (Neon Postgres or in-memory) | `app/store.py`, `supabase/schema.sql` |

## Safety rules, and where they are tested
1. Refuses to start unless the base URL is exactly `https://paper-api.alpaca.markets` (`tests/test_gate.py`).
2. The AI never places orders; only the gate does.
3. No secrets in the repo: everything comes from environment variables (see `.env.example`).
4. Nothing invented: news items carry their real link, fills come from Alpaca, nothing is backdated.
5. Each gate rule has tests (`tests/`), including exits with the AI down, email spoofing, and symbol collisions.
6. No human action is needed while it runs; failures are logged as incidents and retried.

Run the tests: `pip install -r requirements.txt pytest && pytest`

## Email
- Sends the daily report 60 minutes before the US open (a late start sends one report marked LATE).
- Reads rule changes only from `squad_1@pg27.mesaschool.co`, and only if Gmail recorded SPF=pass and DKIM=pass for that domain. Other mail is information only. Mail is read-only (PEEK).

## Configuration
Environment variables: see `.env.example`. Hosting: Render (free web service, kept awake by an uptime monitor pinging `/healthz`). Database: Neon Postgres.

## Deviations from the original brief
See `ASSUMPTIONS.md` (Neon instead of Supabase, Gemini instead of Claude, a school Google Workspace mailbox, free hosting).

# Assumptions (Phase 1)

- Python 3.9 locally; code avoids 3.10+ syntax. Host should run 3.11+.
- Market orders, whole shares, `day` time-in-force. No fractional, no shorts, no margin.
- No new buys on the final day (18 Dec). Last buy date is 17 Dec (`last_buy_date`), so every position has a sell before the 18 Dec close.
- A 2% cash reserve is kept on top of "cash minus pending buys".
- Buy size: 4.5% target, hard buy cap 9%, trim above 10% back to 9%.
- News older than 48 hours does not count as a "recent" event.
- Emailed rule changes (Phase 3) are clamped to `SAFETY_BOUNDS`: they can tighten risk, never loosen the pilot's original limits.
- Exits sell what Alpaca actually holds, not our stored qty. Positions at Alpaca we have no record of are reported as unhealthy (buys stop), not sold, except nothing is auto-sold on suspicion.
- This folder sits inside an unrelated, uncommitted Next.js project (`all-in-capital-triage`). Anchorline is self-contained here and should get its own git repo before the hand-in.
- AI provider: the spec says Claude `claude-sonnet-5-5`; the project owner chose to supply a Gemini API key instead. Phase 2 will put the model behind one small provider interface (structured JSON in, validated JSON out, tokens and cost logged) so either can be used. This departs from the spec and should be stated in the hand-in.
- Database: Neon Postgres (direct `DATABASE_URL`) instead of Supabase, because the owner's Supabase was overloaded.

## Phase 2
- Cycle runs every 5 minutes (`CYCLE_MINUTES`). Order of work: exits and reconciliation, health check, news intake and AI, then queued buys. Exits never depend on AI, news or email.
- Buys are sent only while Alpaca says the market is open. Overnight news is judged by the AI and queued; the gate re-checks it at the open (stale news expires after 48h).
- Sources: Alpaca news (items with 1 to 3 tickers), SEC EDGAR 8-K current filings (needs `SEC_CONTACT_EMAIL`), Fed press releases as macro context only (never traded).
- The AI sees up to 25 new items per call, may only pick a ticker already attached to the item, and its output is validated. News text is fenced as untrusted data in the prompt.
- Max 5 new buys per day (`max_buys_per_day`), so the system never trades just to reach 20.
- Client order IDs are a hash of event+ticker, so a repeated submit is rejected by Alpaca as a duplicate.
- A rejected or expired unfilled buy still uses up its news event (no retry), to stay on the safe side.
- Gemini cost is logged per call from `GEMINI_PRICE_*` env values (0 until the real prices are set). Thinking tokens are counted as output.

## Phase 3
- Mail: Gmail SMTP to send and IMAP to read, with an app password. The reader only searches for messages whose From matches the allowed sender, opens them read-only (PEEK) and never fetches any other message.
- Trust rule: the exact address `squad_1@pg27.mesaschool.co`, plus SPF=pass and DKIM=pass in the first Authentication-Results header added by Gmail, with the SPF and DKIM domains matching `mesaschool.co`. Plus-addressed senders (for example `squad_1+c01@...`) are NOT the allowed sender and are treated as information only. If the real Karthik emails arrive from such an address they would not be applied; the owner should check this.
- A change email is turned into settings by the AI, then every value is validated in code. All requested changes are applied together; tightening a limit also lowers dependent limits. Unclear or invalid parts are not guessed: buys are paused and the report says so. A later clear email (for example "resume buying") unpauses.
- Verified senders may amend the pilot only inside sanity limits (`SAFETY_BOUNDS`): at most 25% per stock and 10 hold days. Real money, margin, shorting and secrets cannot be changed by email at all.
- The report is sent in the 60 minutes before the US open, once per session. If the service starts later than that on a session day, one report is sent marked LATE; nothing is backdated.
- Symbol-collision guard: Alpaca news often tags foreign-listed companies with short symbols that are different US securities (for example EDV, IGE). A buy needs a main US exchange listing and the asset name (or the exact ticker) in the story.
- If the AI is down when a rule email arrives, the email is left unprocessed and retried each cycle.

## Phase 4 and 5
- Dashboards are public and read-only, with no login, as the brief asks. They show structured outcomes only: no keys, no email text. The family page splits the single $100,000 portfolio 1/14 each; the brief does not say how, so this is an assumption stated on the page.
- AI cost is computed from token counts times `GEMINI_PRICE_*` settings. If they are zero (free tier), the dashboard shows $0.0000 while still showing calls and tokens. Hosting and database are on free plans ($0).
- Gemini calls fall back to a lighter model after a timeout or 5xx; each attempt is logged.
- Source trust: starts at 1.00, range 0.20 to 1.50. Changes only after a trade closes: delta = return% x 4, capped at +/-0.10 per trade, one update per position, every change logged in `trust_log` and shown on the dashboard. Trust only ranks proposals; the rule gate is unchanged.

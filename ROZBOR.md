# Market Sentinel AI (repo `grepic/ai_trader`): full analysis

- **Repo:** `grepic/ai_trader`, branch `claude/ai-trading-assistant-mvp-lGqh9`. There are 5 commits, from 2026-05-12 to 2026-05-13, all made by the Claude Code session `session_01ATbc6nhAhfK2Z9jN6mvfwC`.
- **Analysed on:** 2026-12-14. This was a read-only pass. Nothing was installed, nothing in the repo was changed, and no broker, market-data or LLM API was called.
- **Size:** about 10,300 lines, 106 files. The backend is FastAPI (Python) and the frontend is React + TS + Vite + Tailwind.
- **Disclaimer:** this is a review of code, not financial advice. The app must stay on paper trading. It should not go anywhere near real money until the problems below are fixed and it has run on paper for months.

---

## 1. Original prompt (verbatim) and later asks

### 1.1 The original prompt

This was the first user message of the session, sent on 2026-05-12 at 18:35 UTC from web claude.ai. It is reproduced word for word:

```text
You are a senior full-stack fintech engineer. Build a complete MVP application for an automated AI-powered stock trading assistant.

IMPORTANT:
This app must start in PAPER TRADING mode only. Real-money trading must be disabled by default and protected behind explicit environment variables, confirmation flags, and risk limits.

PROJECT GOAL:
Create an application that automatically collects financial/news/social/political information, verifies the information from multiple sources, analyzes likely stock impact, generates BUY/SELL/HOLD signals, optionally executes paper trades, and sends me real-time and daily reports showing what the bot is doing, current positions, profit/loss, risk, and reasoning.

APP NAME:
Market Sentinel AI

TECH STACK:
- Backend: Python 3.11+
- API: FastAPI
- Database: PostgreSQL
- ORM: SQLAlchemy or SQLModel
- Background jobs: Celery + Redis or APScheduler for MVP
- Frontend dashboard: React + TypeScript + Vite
- Broker integration: Alpaca paper trading first
- AI integration: OpenAI-compatible API wrapper
- Notifications: Email + Telegram Bot
- Containerization: Docker + docker-compose
- Testing: pytest
- Code quality: ruff, black, mypy where practical

CORE MODULES TO BUILD:

1. Data Ingestion Engine
Collect and normalize data from multiple source types:
- Financial news APIs
- SEC filings / company announcements
- Earnings calendar
- Macro/political news
- Social media sources such as X/Twitter, Reddit, Stocktwits where API keys are available
- Market price data: OHLCV, volume, premarket/after-hours if available
- Watchlist tickers from database/config

Create clean interfaces so each source can be added or removed easily.

2. Source Verification Engine
Every detected news item, rumor, tweet, or social post must be scored before trading.

Implement a confidence model with these fields:
- source_name
- source_type
- source_url
- author/account
- published_at
- ticker_detected
- event_type
- sentiment
- credibility_score
- corroboration_score
- duplicate_story_score
- market_reaction_score
- final_confidence_score
- recommended_action: TRADE_ALLOWED, ALERT_ONLY, IGNORE

Rules:
- SEC filing / official company investor relations source = very high trust
- Reuters/Bloomberg/AP/official exchange data = high trust
- Verified journalist or known financial account = medium/high trust
- Large social account = medium trust but requires confirmation
- Unknown social account = low trust
- Single unverified rumor must never trigger automatic trade
- If multiple sources are just reposting the same original rumor, do not count them as independent confirmations
- Require at least 2 independent credible sources for automatic trading unless the source is official SEC/company filing

3. AI Analysis Engine
For each verified event, AI should produce structured JSON:
{
  "ticker": "TSLA",
  "event_summary": "...",
  "event_type": "earnings | lawsuit | CEO | product | merger | macro | political | analyst_rating | rumor | other",
  "sentiment": "positive | negative | neutral | mixed",
  "confidence": 0-100,
  "expected_time_horizon": "minutes | hours | days",
  "expected_price_impact": "low | medium | high",
  "risk_level": "low | medium | high | extreme",
  "trade_decision": "BUY | SELL | SHORT | COVER | HOLD | ALERT_ONLY | IGNORE",
  "reasoning_summary": "...",
  "sources_used": [...]
}

Do not rely only on the AI. AI output must go through deterministic risk rules before any order is placed.

4. Trading Strategy Engine
Create strategy logic for:
- News momentum strategy
- Earnings surprise strategy
- Social rumor alert-only strategy
- Price/volume confirmation strategy
- Stop-loss and take-profit logic
- Cooldown period after each trade
- Max trades per ticker per day
- Max total trades per day

MVP trading rule example:
Only paper trade if:
- final_confidence_score >= 80
- source_quality is high or verified by multiple independent credible sources
- price volume confirms direction
- daily loss limit not exceeded
- ticker is in allowed watchlist
- market is open
- spread/liquidity acceptable
- no major conflicting signal exists

5. Risk Management Engine
This is mandatory.

Implement:
- PAPER_TRADING_ONLY=true by default
- REAL_TRADING_ENABLED=false by default
- max daily loss
- max position size
- max open positions
- max trade size
- max ticker exposure
- stop-loss
- take-profit
- trailing stop optional
- no trading during extreme volatility unless explicitly allowed
- no trading on unknown/unverified rumors
- emergency kill switch
- manual pause/resume trading
- full audit log for every decision

Example default config:
MAX_DAILY_LOSS_USD=50
MAX_TRADE_SIZE_USD=25
MAX_OPEN_POSITIONS=5
MIN_CONFIDENCE_TO_TRADE=80
MIN_CONFIDENCE_FOR_ALERT=50
ALLOW_SHORTING=false
ALLOW_OPTIONS=false
REAL_TRADING_ENABLED=false

6. Broker Integration
Use Alpaca paper trading first.

Implement:
- get account status
- get positions
- submit market/limit orders
- close position
- cancel orders
- retrieve order history
- calculate realized and unrealized P/L

All broker functions must be behind an abstraction layer:
BrokerClient interface
AlpacaBrokerClient implementation
MockBrokerClient for testing

7. Reporting System
Create real-time and daily reporting.

Reports must include:
- current account value
- cash balance
- open positions
- unrealized profit/loss
- realized profit/loss
- daily profit/loss
- number of trades today
- win/loss count
- best trade
- worst trade
- active alerts
- signals ignored and why
- trades executed and why
- confidence score for each trade
- risk status
- bot status: running / paused / emergency stopped

Send reports via:
- Telegram message
- Email
- Dashboard

Create these report types:
A. Real-time alert:
“When important verified news happens”
B. Trade execution alert:
“When bot buys/sells”
C. Risk alert:
“When daily loss, volatility, or suspicious event appears”
D. Daily summary report:
“At end of trading day”
E. Morning pre-market report:
“Before market opens”

8. Dashboard
Build a clean React dashboard with pages:

- Overview
  - bot status
  - paper/live mode
  - today’s P/L
  - open positions
  - account equity
  - daily trades
  - risk limit usage

- Signals
  - latest AI signals
  - confidence score
  - source verification status
  - action: traded / alert only / ignored

- Trades
  - executed trades
  - entry/exit
  - profit/loss
  - reason for trade
  - related news sources

- Sources
  - list of collected news/social posts
  - source credibility
  - duplicate detection
  - verification result

- Risk Controls
  - pause bot
  - resume bot
  - emergency stop
  - edit risk limits
  - toggle paper/live mode but live mode must require env approval

- Settings
  - watchlist tickers
  - API keys status
  - notification settings

9. Database Models
Create tables/models for:

UserConfig
WatchlistTicker
SourceItem
VerifiedEvent
AISignal
TradeDecision
Order
PositionSnapshot
PortfolioSnapshot
RiskEvent
DailyReport
SystemLog

Every trading decision must be auditable:
- what data came in
- what sources confirmed it
- what AI said
- what risk engine decided
- whether trade was executed
- exact reason if ignored

10. Backtesting Engine
Create a simple backtesting module:
- load historical price data
- replay past events/signals
- simulate trades
- output performance metrics

Metrics:
- total return
- win rate
- max drawdown
- average win
- average loss
- Sharpe-like simple ratio
- number of trades
- best/worst trade

11. Safety Requirements
The app must never:
- trade real money by default
- trade based only on one unverified social post
- exceed daily loss limit
- trade if broker/account status is abnormal
- trade if confidence is below threshold
- hide reasoning
- execute if emergency stop is active

Add a visible disclaimer in dashboard:
“This software is for research and educational purposes. It is not financial advice. Paper trading is enabled by default. Real trading involves risk of loss.”

12. Environment Variables
Create .env.example with:

DATABASE_URL=
REDIS_URL=
OPENAI_API_KEY=
ALPACA_API_KEY=
ALPACA_SECRET_KEY=
ALPACA_BASE_URL=https://paper-api.alpaca.markets
PAPER_TRADING_ONLY=true
REAL_TRADING_ENABLED=false
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=
EMAIL_SMTP_HOST=
EMAIL_SMTP_PORT=
EMAIL_USERNAME=
EMAIL_PASSWORD=
MAX_DAILY_LOSS_USD=50
MAX_TRADE_SIZE_USD=25
MAX_OPEN_POSITIONS=5
MIN_CONFIDENCE_TO_TRADE=80
MIN_CONFIDENCE_FOR_ALERT=50
ALLOW_SHORTING=false
ALLOW_OPTIONS=false

13. API Endpoints
Create FastAPI endpoints:

GET /health
GET /api/overview
GET /api/signals
GET /api/signals/{id}
GET /api/trades
GET /api/positions
GET /api/reports/daily
GET /api/sources
GET /api/risk/status
POST /api/bot/pause
POST /api/bot/resume
POST /api/bot/emergency-stop
POST /api/watchlist
DELETE /api/watchlist/{ticker}
POST /api/backtest/run

14. Background Jobs
Create scheduled jobs:

- collect_market_data every 1 minute during market hours
- collect_news every 2-5 minutes
- collect_social_data every 5-10 minutes
- verify_sources after new data arrives
- generate_ai_signals after verification
- run_trading_decisions after signal generation
- portfolio_snapshot every 5 minutes
- send_daily_report after market close
- send_morning_report before market open

15. Folder Structure
Use this structure:

market-sentinel-ai/
  backend/
    app/
      main.py
      config.py
      database.py
      models/
      schemas/
      api/
      services/
        data_ingestion/
        verification/
        ai_analysis/
        strategy/
        risk/
        broker/
        reporting/
        backtesting/
      jobs/
      tests/
    requirements.txt
    Dockerfile
  frontend/
    src/
      pages/
      components/
      api/
      hooks/
      types/
    package.json
    Dockerfile
  docker-compose.yml
  .env.example
  README.md

16. Deliverables
Build the complete MVP with:
- working backend
- working frontend dashboard
- database migrations or table creation
- mock data mode
- Alpaca paper trading integration
- Telegram/email reporting stubs
- risk management
- audit logs
- README with setup instructions
- example commands to run locally with Docker

17. Implementation Priority
Phase 1:
- backend structure
- database models
- config
- mock data ingestion
- AI signal schema
- risk engine
- mock broker
- dashboard overview

Phase 2:
- Alpaca paper trading
- reporting
- Telegram alerts
- source verification
- strategy engine

Phase 3:
- backtesting
- real news APIs
- social APIs
- advanced dashboard

18. Coding Instructions
Write clean production-style code.
Use type hints.
Add comments where logic is complex.
Do not hardcode API keys.
Use dependency injection where helpful.
Make all trading decisions explainable.
Include unit tests for:
- confidence scoring
- risk checks
- no-trade on unverified rumor
- daily loss limit
- max trade size
- broker mock order execution

Start by creating the project structure, then implement the backend MVP, then the frontend dashboard, then docker-compose and README.
```

### 1.2 Later user messages, in Czech, in order

| When (UTC) | Message | Effect on requirements |
|---|---|---|
| 05-13 06:49 | "pokračuj" (continue) | Led to Phase 2 (commit `64c44f9`). |
| 05-13 08:01 | "jak to vypadá?" (how does it look?) | Status question. |
| 05-13 14:59 | "pokrračuj" (continue) | Led to Phase 3 (commit `43d2fee`). |
| 05-13 15:23 / 15:25 | "co dál je potřeba?" / "všechno" (what else is needed? / everything) | Led to "production hardening" (commit `d139937`). |
| 05-13 15:31 | "jak to tedy teďka funguje…?" (so how does it work now?) | Explanation only. |
| 05-13 15:35 | "a bude to samo kupovat a prodávat opce akcie atd?" (will it buy and sell options, stocks etc. on its own?) | The session answered: stocks on paper only, options not implemented, live trading not recommended without long paper testing. |
| 05-13 15:39 | "takže doporučuješ 2 aplikace…?" (so you recommend 2 apps?) | The session recommended one app, with this path: paper first for 1–3 months, then real data, then tiny live trades, then options maybe. |
| 05-13 16:00 / 16:09 | "takže co teď dokončit?" / "ano" (so what to finish now? / yes) | Led to the yfinance prices, the SL/TP monitor and the manual close button (commit `2217521`). |
| 05-13 16:15 | "co teď potřeba dodělat?" (what still needs doing?) | This was the last exchange. The session's own to-do list was: test with real Alpaca paper and OpenAI keys, add a migration, add a Vite `/ws` proxy, use limit orders, use real Reddit/StockTwits, add a walk-forward backtest, and verify the frontend build. None of these were done after that. |

No message changed the core spec. The user's later questions only confirmed the direction: paper trading first, stocks only, no options.

---

## 2. What it is

Market Sentinel AI is a single-process FastAPI service. It starts an APScheduler inside the API process and runs this pipeline:

```
Sources (mostly mock) ──every 2 min──► SourceItem (DB, dedup by hash)
   └─every 1 min─► VerificationEngine (keyword heuristics + credibility table)
        └─► AIAnalyzer (OpenAI-compatible chat completion, or rule-based fallback)
             └─► Strategy filter (5 named strategies, 3 active)
                  └─► RiskEngine (deterministic checks)
                       └─► Broker.submit_market_order (MockBroker in-memory, or Alpaca REST)
Jobs: portfolio snapshot (5 min), SL/TP monitor (5 min), risk monitor (10 min),
      morning report 14:00 UTC, daily report 21:30 UTC → Telegram / e-mail / DB
Dashboard: React SPA, 10 pages, REST polling + WebSocket /ws push
```

Here is how each part is built:

- **LLM:** it is an OpenAI-compatible `POST {OPENAI_BASE_URL}/chat/completions` call made with raw `httpx`. The default model is `gpt-4o-mini` and it uses `response_format: json_object` (`analyzer.py:83-128`). With no key, a keyword rule fallback is used (`analyzer.py:170-212`).
- **Prices:** yfinance (`price_feed.py`) is used by the mock broker. The Alpaca client asks Alpaca for prices, but on the wrong host (see B4).
- **Storage:** PostgreSQL in Docker, SQLite in tests. Redis is started by compose but nothing uses it.

---

## 3. What actually works (with evidence)

| Area | Status | Evidence |
|---|---|---|
| Project layout, 12 ORM models, audit chain SourceItem → VerifiedEvent → AISignal → TradeDecision → Order, SystemLog | Done, matches the spec | `models/core.py:42-311`. Migration `b06bbfea96cd` creates all 12 tables. |
| Safe defaults: `PAPER_TRADING_ONLY=true`, `REAL_TRADING_ENABLED=false`, and a validator that refuses real=true while paper=true | Works, but only at config level (see A2) | `config.py:44-45, 77-87`. docker-compose also forces `"true"/"false"` (`docker-compose.yml:54-55`). |
| All 15 required endpoints, plus `/api/logs`, `/api/trades/orders`, `/api/positions/portfolio`, `POST /api/positions/{t}/close` and `/ws` | Present | `api/routers/*`, `main.py:282-292` |
| Verification scoring with all the required fields, and dedup hash | Present, heuristic | `verification/engine.py` |
| LLM signal call with field validation, clamped confidence, and "extreme risk → ALERT_ONLY" | Real when a key is set. Not run here. | `analyzer.py:130-168` |
| Strategy layer; the social-rumor strategy never trades | Present (only 3 of 5 strategies active by default) | `strategies.py:296-339` |
| Risk engine: emergency stop, pause, market open, confidence ≥ 80, extreme risk, no shorting, daily loss, max open positions, 3 trades per ticker, cooldown, trade size, price ≥ $1 | Code present. Several checks are never fed real data (A1, A4). | `risk/engine.py:111-219` |
| Mock broker (fills, cash, positions, yfinance live price with a 5-minute cache) | Works, in memory only | `mock_broker.py` |
| Alpaca REST client (account, positions, market and limit orders, cancel, orders, clock) | Partially works (B4) | `alpaca_broker.py` |
| Telegram and SMTP senders, five report formats | Real implementations, not stubs | `reporting/reporter.py` |
| Scheduler with 7 jobs | Runs inside the API process | `jobs/scheduler.py:359-432` |
| WebSocket broadcast, and a frontend hook with reconnect and backoff | Works in the nginx build. Not in Vite dev (C10). | `ws/*`, `hooks/useWebSocket.ts` |
| Frontend: 10 pages, sidebar, disclaimer text exactly as requested | Present. The build has never been verified. | `Overview.tsx:171-177`, `Layout.tsx:71` |
| CLI with 8 commands | Present | `backend/cli.py` |
| Tests: 123 test functions | The session reported "123 passed" on 2026-05-13. Not reproduced here, because installs are needed. | `app/tests/*` |
| Syntax | Every `.py` file compiles on Python 3.13 (`py_compile` OK) | Run during this review |

**Is the "AI" real?** Yes, but only when `OPENAI_API_KEY` is set. Even then, the LLM sees only one headline plus up to 1,000 characters of text and a few scores. It gets no price, volume or market context. Everything else is keyword heuristics: sentiment, event type and "market reaction" (which is really just how fresh the item is). Without a key, the whole system is rule-based. In practice it then never trades (B1).

---

## 4. What is missing or broken

Severity levels: **A = critical (safety)**, **B = blocks the core function**, **C = wrong results or incomplete**, **D = minor**.

### A. Critical safety issues

**A1. The emergency stop and Pause buttons do not stop the automatic bot.**
- The API uses one `RiskEngine` singleton (`api/deps.py:16-25`). The scheduler creates a different one (`jobs/scheduler.py:26-35`).
- `/api/bot/pause` and `/api/bot/emergency-stop` (`api/routers/risk.py:46-78`) only change the API's instance.
- `job_process_signals` (`scheduler.py:55-67`) keeps trading with the scheduler's instance, which is still "running".
- After an emergency stop closes all positions, the next one-minute run can open new ones.
- The CLI `emergency-stop` (`cli.py:265-287`) builds a third instance in another process, so it has no effect on the server at all.
- All of this state lives in memory, so a restart silently clears an emergency stop.

**A2. Choosing the broker ignores the paper/live safety flags. Live orders are possible while the app claims "PAPER".**
- `factory.py:28-37` builds an `AlpacaBrokerClient` for any `ALPACA_BASE_URL` as long as the keys exist.
- The `paper_mode` argument is never sent to Alpaca (`alpaca_broker.py:259-306`).
- The "paper mode safety" check in the risk engine can never fail. `is_paper_mode` is defined as `paper_only or not real` (`config.py:94-95`), so `not is_paper_mode and not real_trading_enabled` is always False (`risk/engine.py:136`).
- Result: if someone puts live keys and `https://api.alpaca.markets` in `.env`, orders go to the live account even with `PAPER_TRADING_ONLY=true`. The dashboard would still show "Paper", because it reads the config flag (`risk/engine.py:230`), not `broker.is_paper`.
- The README's "Enabling Real Trading" steps 3–4 (`README.md:365-371`) are therefore enough by themselves.
- Today this is masked by B4, which blocks all Alpaca trades. Once B4 is fixed, this path becomes live.

**A3. The "single unverified rumor must never trigger a trade" rule is not enforced deterministically.**
- The pipeline stops only on verification `IGNORE`. Items marked `ALERT_ONLY` still go to the AI and can be traded (`trading_service.py:118-120`).
- The risk gate checks the LLM's own `confidence` (`risk/engine.py:150`). Verification's `final_confidence_score` never caps it.
- The social-rumor strategy is not in the default set (`strategies.py:339`), and `news_momentum` accepts any BUY/SELL.
- So if the LLM returns `BUY` with confidence 85 for a single Reddit post, the trade can happen.
- The LLM prompt asks for ≤ 50 in that case (`analyzer.py:36`), but nothing in code enforces it.

**A4. The daily loss limit and the per-ticker trade limit never fire.**
- `record_trade_result()` is called only in tests (checked with grep). So `_daily_loss_usd` and `_trades_today` stay at 0.
- The daily-loss check (`risk/engine.py:167`), the "3 trades per ticker" check (`:182`) and the 70%/100% risk alerts (`scheduler.py:217-254`) therefore never trigger.
- The dashboard's "trades today" is always 0.

**A5. Logic that can sell when it should hold, and can short.**
- The `analyst_rating` and `conservative` strategies return `should_trade=True` with action `HOLD` (`strategies.py:288-293, 321-326`).
- The trading service then uses the AI's `trade_decision`, not the strategy's action (`trading_service.py:221`). It maps anything that is not `BUY` to `"sell"` (`:261`).
- So a `HOLD` signal sends a **sell** order, and `COVER` also becomes a sell.
- No check stops a `SELL` on a ticker that is not held. Mock rejects it, but on a real broker account that allows shorting this opens a **short**, while `ALLOW_SHORTING=false` only blocks the literal words `SHORT` and `COVER`.

**A6. The size multiplier is applied after the risk check.**
- `trading_service.py:212-216` multiplies the risk-approved quantity by up to 1.5 (`news_momentum` with high impact).
- So `MAX_TRADE_SIZE_USD=25` can become $37.50.

**A7. There is no authentication, and the services are exposed.**
- No endpoint has authentication. Anyone who reaches port 8000 can emergency-stop, close positions or edit the watchlist. The only control is a rate limit (`rate_limit.py`).
- `docker-compose.yml` publishes Postgres 5432 (password `sentinel`), Redis 6379 and the API 8000 on all interfaces.
- This is not safe on any internet-facing host.

### B. Blocks the core function ("it never really trades")

**B1. With the default config the pipeline cannot place a single trade.** Three separate blockers:
- (a) `MAX_TRADE_SIZE_USD=25` is less than the share price of every default ticker (AAPL, MSFT, NVDA, TSLA, GOOGL, AMZN, META, SPY). The risk engine requires at least one whole share's worth: `max_spend < current_price → blocked` (`risk/engine.py:198-204`). Fractional or notional orders are not used. This is why the session changed the test prices to $10.
- (b) With no LLM key, confidence comes from verification. Its maximum is about 67.6, because corroboration is always 0 (see B2). I reproduced this by running the real `VerificationEngine` here: SEC scored 59.6, a fresh Reuters item 64.0, CNBC 59.2 and Twitter 42.0. The fallback needs ≥ 75 for BUY/SELL (`analyzer.py:181-186`) and risk needs ≥ 80. So the result is always ALERT_ONLY or HOLD.
- (c) With Alpaca keys, every price is 0 (B4), so the "penny stock" check blocks everything (`risk/engine.py:212`).

**B2. Corroboration is always 0.**
- Ingestion throws away any item whose dedup hash already exists (`ingestion_service.py:63-70`). Verification counts corroboration through that same hash (`verification/engine.py:187-209`), so a second source for the same story is never stored.
- The verifier is also rebuilt for every job run (`trading_service.py:50`), and `existing_hashes` is never passed in.
- Even when it does count, it counts SourceItem IDs, not independent outlets. It also ignores how credible the corroborating sources are. That is exactly what the spec forbids.

**B3. Docker startup is broken.**
- `docker-entrypoint.sh` runs `alembic upgrade head` under `set -e`.
- `alembic/env.py:26-29` rewrites the URL to `postgresql+psycopg2://`, which is not in `requirements.txt`. It then passes that URL to `async_engine_from_config` (`:54-60`), which needs an async driver.
- So the migration fails, the backend container keeps restarting, and the frontend (`depends_on: service_healthy`) never starts.
- The README quick start (`docker compose up -d`) therefore does not work.
- Tests do not catch this because they use SQLite and `create_all`.

**B4. The Alpaca integration is incomplete.**
- **Prices:** quotes are requested from the *trading* host (`/v2/stocks/{t}/quotes/latest` on `paper-api…`, `alpaca_broker.py:356-367`). Alpaca serves market data from a separate data host, so this always returns `None`, the price becomes 0, and the trade is blocked.
- **Closing positions:** `close_position` always returns `None` (`:311-317`). So the manual close endpoint answers 500 even after the position was closed (`positions.py:157-159`). The SL/TP monitor logs "failed" and skips the alert and the RiskEvent (`scheduler.py:312-315`). The emergency stop reports nothing closed.
- **Order status:** Alpaca returns `accepted`/`new`, not `filled`, but the pipeline treats anything other than `filled` as failed (`trading_service.py:293-333`). So `executed` stays False, no cooldown is set, and the SL/TP monitor never finds the trade (`scheduler.py:281`). There is no job that syncs order status.

**B5. `GET /api/positions` returns 500 as soon as any position exists.**
- `positions.py:101-116` validates `PositionSnapshotOut` before `flush()`. At that point `id` is still `None` (the column default is applied on INSERT), but the schema requires `id: str` (`schemas/core.py:146-147`).
- The test covers only the empty list.
- The Positions page therefore breaks exactly when it matters.

**B6. `cp .env.example .env` breaks "mock mode".**
- The placeholder values (`sk-your-openai-key-here`, `your-alpaca-paper-key`, the Telegram and e-mail placeholders) are non-empty. So `has_alpaca`, `has_openai`, `has_telegram` and `has_email` all become True (`config.py:97-111`).
- The app then calls Alpaca with fake keys (401s; `/api/overview` fails), calls OpenAI with a fake key on every item, and tries an SMTP login to Gmail.
- There is also a typo: `.env.example:50` says `ALPHAVATAGE_KEY`, but the code reads `ALPHAVANTAGE_KEY`.

**B7. Mock data is always on, disguised as real outlets, and runs out.**
- `get_all_sources()` always includes MockSEC, MockNews, MockSocial and the mock EarningsCalendar, even when real keys exist (`sources.py:442-458`). There is no switch to turn them off.
- Mock news is labelled "Reuters", "Bloomberg", "AP" and so on, with made-up URLs (`sources.py:69-73`). Fake events can therefore drive paper orders and real-looking Telegram alerts.
- Dedup is permanent, so each template × ticker can appear only once. After a few hours the mock stream dries up.

### C. Wrong results or incomplete versus the spec

**C1. P&L and the reports are wrong.**
- Realized P&L pairs every sell with the oldest buy ever made, with no FIFO quantities (`pnl_tracker.py:43-58`).
- Win/loss is computed as `entry − 1.01×stop`, which is always positive, so every trade counts as a "win" (`:84-96`). The best and worst trade figures are therefore meaningless.
- SL/TP, manual and emergency closes are never saved as `Order` rows, so their P&L is lost.
- The mock broker sets `last_equity = equity`, so daily P&L is always 0 (`mock_broker.py:55`).
- `signals_ignored` is hard-coded to 0 (`scheduler.py:158`).

**C2. The backtest is not a backtest.**
- Entries are random (`engine.py:293-301`), and the `strategy` parameter is ignored. It does not replay stored events or signals.
- Calendar dates are mapped onto a list of trading days (`:290`).
- Randomness is seeded with `hash()`, which changes every time the process starts, so results are not reproducible.
- Newer yfinance versions return MultiIndex columns, so `data["Close"].tolist()` probably fails and the code silently falls back to synthetic data (`price_feed.py:294`). The test mocks a flat DataFrame, so it does not catch this.
- The endpoint runs the blocking download inside the async handler, which freezes the API and the scheduler (`routers/backtest.py:217-226`).

**C3. Risk features required by the spec are missing:**
- max total trades per day
- max ticker exposure and max position size (`WatchlistTicker.max_position_usd` is stored but unused)
- trailing stop
- the extreme-volatility gate
- a check that the broker account is in a normal state (`account.status` is never checked)
- spread/liquidity checks
- conflicting-signal checks
- price/volume confirmation (also listed as a strategy)

Also, SL/TP levels are computed for longs only (`risk/engine.py:208-209`) but are applied to SELL decisions too.

**C4. Market hours and time zones are wrong.**
- The mock broker says the market is always open (`mock_broker.py:38, 209`), so it trades at night and on weekends.
- The cron jobs are fixed in UTC. The "pre-market" report at 14:00 UTC is 10:00 ET in summer, after the open. The reports also run on weekends.
- Ingestion runs 24/7.

**C5. Data sources:**
- There is no X/Twitter source even though there is a config key for it.
- There is no macro or political feed, and no OHLCV/volume ingestion.
- The earnings calendar is a mock.
- Reddit uses the unauthenticated `.json` endpoints and StockTwits the public stream. Both are likely rate-limited or blocked today.
- NewsAPI uses only the first 4 tickers (`sources.py:174`), and its free tier is delayed.

**C6. Text heuristics are fragile.**
- Sentiment matches substrings. I verified here that "execute plan to define strategy" comes out *negative*, because "execute" contains "cut" and "define" contains "fine".
- `market_reaction_score` is just freshness, with no price reaction (`verification/engine.py:215-228`).

**C7. Missing endpoints and UI against the spec:**
- editing risk limits (`RiskControls.tsx:179` tells the user to edit `.env`)
- a paper/live toggle display that reads the broker
- notification settings
- real API-key status (Settings shows only the env variable names, `Settings.tsx:106-113`)
- resetting the emergency stop
- broker order history
- on the Trades page: exit price, P/L and related news sources

**C8. Telegram problems.**
- The HTML parse mode is used without escaping headlines, so a `<` in a title makes Telegram reject the message.
- Every ALERT_ONLY with confidence ≥ 50 sends a message, which is spam.
- SMTP is synchronous inside async code.

**C9. Code quality tooling is missing.** There is no ruff, black or mypy configuration. Only ruff is pinned. There is also no CI.

**C10. Frontend tooling problems.**
- There is no `package-lock.json`.
- The Vite proxy has no `/ws` entry (`vite.config.ts`).
- In `docker-compose.dev.yml`, `VITE_API_URL` is never used (`client.ts:17` uses `BASE=''`), and the Vite proxy points at `localhost:8000` *inside the frontend container*, so the backend is unreachable in dev mode.
- `npm run lint` uses ESLint 9 with `--ext` and no `eslint.config.js`, so it fails.
- `tsc && vite build` was never run, as the session itself admits.

### D. Minor

1. Redis is unused. Either use it or drop it from compose.
2. `overview.py:280` hard-codes `max_open_positions=5`.
3. `LICENSE` is referenced but missing.
4. `httpx` is listed twice, `yfinance`/`pandas` are unpinned, and test tools sit in the production requirements.
5. `conftest.py:9` sets a fake `OPENAI_API_KEY`, so any test that forgets to mock the analyzer makes a real HTTPS call. Some API tests can also reach yfinance.
6. `asyncio.get_event_loop()` is used inside coroutines (`price_feed.py:244, 274`). It works, but `get_running_loop()` is the right call.

---

## 5. Safety review: can it place a live order?

- **Default (`docker compose`, `.env` copied from the example):** no live orders. The fake Alpaca keys get 401, and Docker does not start anyway (B3).
- **Path to a live order:** set real **live** Alpaca keys and `ALPACA_BASE_URL=https://api.alpaca.markets`. Nothing else is needed: the two safety flags are not consulted when the broker is chosen (A2).
  - Today, B4 (price = 0) and B1(a) (whole-share sizing) block the pipeline's own buys.
  - But the **close-position endpoint, the emergency stop and the SL/TP monitor all call `close_position` on the live account directly** (`positions.py:147-166`, `risk.py:63-78`, `scheduler.py:312`). Those are live orders today, with no flag check.
  - Fixing B4 without fixing A2 first would also turn on live buys and sells, including the HOLD-sells and the shorting in A5.
- **Guards that do exist:** the config validator, compose forcing paper=true, the risk confidence gate, the extreme-risk override, the price ≥ $1 rule, and the rate limit on bot-control endpoints.
- **Guards that are effectively missing:** an effective kill switch (A1), the daily loss limit (A4), a check that the broker really is paper, authentication (A7), and checks against SELL-without-position and shorting (A5).
- **Recommendation:** for now, make live trading impossible in code, by refusing any Alpaca URL other than `paper-api`, until everything in section 7 phase 0 is done and the app has run on paper for 1–3 months. This is research software, not financial advice.

---

## 6. What needs the owner

| Item | Why | Notes |
|---|---|---|
| **LLM key** (OpenAI, or another OpenAI-compatible endpoint plus `OPENAI_BASE_URL`/`OPENAI_MODEL`) | Without it the bot never trades (B1b) | Decide on a provider and a cost cap. The code calls the API for every unprocessed item, up to 50 a minute. |
| **Alpaca *paper* account keys** | For real paper trading instead of the in-memory mock | Paper keys only. Confirm that the account allows fractional shares. |
| **News source** | Mock news is fake (B7) | Options include NewsAPI (free tier is delayed), Alpha Vantage NEWS_SENTIMENT (free tier is about 25 calls a day), Alpaca's news API if your account has it, and SEC EDGAR (free, but it needs a User-Agent with contact details, which is your decision). |
| Telegram bot token and chat ID; SMTP app password | For the alerts and reports | Optional |
| **Hosting** | Where does it run 24/7? (a VPS or a home server) | Needs authentication or a VPN, and closed DB/Redis ports (A7). |
| **Decisions** | What to build next | (1) Keep mock data, or turn it off automatically once real keys exist? (2) Use fractional or notional orders so that $25 trades work, or raise the trade size? (3) Which strategies are active? (4) Confirm that live trading stays disabled in code for now. (5) Whether to run the 1–3 month paper period the earlier session recommended. |
| **Permission to install** | To run the tests or build the frontend here | `pip install -r requirements.txt` and `npm install` |

---

## 7. Step-by-step plan to finish

Sizes: S is under 2 hours, M is half a day to a day, L is several days.

**Phase 0: safety first** (do all of this before connecting any broker keys)

1. **(S)** Use one shared `RiskEngine` for the API, the scheduler and the CLI. For the CLI, use an endpoint or a DB flag. Add a test that an API pause stops `job_process_signals`.
2. **(M)** Store risk state in the DB, in `UserConfig`/`RiskEvent`: emergency stop, pause, daily loss, trade counters and cooldowns. Load it on startup so an emergency stop survives a restart. Add an explicit, logged "reset emergency stop" endpoint.
3. **(S)** Add a broker guard in `factory.py`. Refuse any non-`paper-api` URL unless `PAPER_TRADING_ONLY=false` and `REAL_TRADING_ENABLED=true`, and also block live completely in this phase. Assert `broker.is_paper == settings.is_paper_mode` at startup and before every order. The dashboard should show `broker.is_paper`.
4. **(S)** Fix the action mapping. Use the strategy's action. Treat HOLD, ALERT_ONLY and IGNORE as no order. SELL only up to the quantity held. COVER means buy. SHORT is allowed only with `ALLOW_SHORTING`.
5. **(S)** Apply the size multiplier before the risk check, or clamp afterwards to `MAX_TRADE_SIZE_USD`.
6. **(S)** Enforce the rumor rule in code. Trade only on verification `TRADE_ALLOWED`. Cap the AI's confidence at the verification score. Social-only items always become ALERT_ONLY.
7. **(S/M)** Add authentication: an API token or basic auth on nginx. Stop publishing 5432 and 6379. Use a strong DB password from `.env`.
8. **(S)** Feed the daily loss and trade counters from real fills (see step 16).

**Phase 1: make it run end to end on paper**

9. **(S)** Fix Alembic: keep the `asyncpg` URL in the async env.py, or add `psycopg2-binary` and use a sync engine. Test `docker compose up` from scratch.
10. **(S)** Fix `/api/positions`: flush before validating, or return the DTO directly.
11. **(S)** Empty the placeholder values in `.env.example` and fix the `ALPHAVANTAGE_KEY` typo. Add a startup log listing which integrations are active.
12. **(S)** Add `MOCK_DATA_ENABLED` (default: on only when no news keys are set). Rename the mock outlets to `mock:reuters` and so on, and mark mock items in the UI and in Telegram.
13. **(S/M)** Allow fractional or notional sizing (Alpaca supports notional market orders) so that `MAX_TRADE_SIZE_USD=25` can trade a $200 stock.
14. **(M)** Finish Alpaca: get quotes from the data host, make `close_position` parse the returned order, treat `accepted/new/partially_filled` correctly, and add an order-sync job that updates `Order` and `TradeDecision`. Use the `/v2/clock` and calendar endpoints.
15. **(M)** Mock broker: real market hours (NYSE calendar). Optionally persist its state.
16. **(M)** Fix the P&L tracker: true FIFO with quantities. Save every close (SL/TP, manual, emergency) as an `Order`. Compute wins and losses from realized P&L. Call `record_trade_result` on each realized close.
17. **(S)** Frontend: add the `/ws` proxy in `vite.config.ts`, fix the dev compose proxy target (`backend:8000`), commit a lockfile, add `eslint.config.js`, and run `tsc && vite build` until it is clean.

**Phase 2: correctness and the rest of the spec**

18. **(M)** Rework corroboration. Store all items and cluster them by story within a time window. Count distinct, credible outlets (≥ 2) instead of item IDs. Ignore syndicated copies.
19. **(M)** Add the missing risk checks: max trades per day, ticker exposure and max position size (use `max_position_usd`), the account status check, spread/liquidity (from the quote's bid and ask), the volatility gate, conflicting signals, and price/volume confirmation (needs OHLCV ingestion). Add a trailing stop if wanted. Compute SL/TP by direction.
20. **(S)** Scheduler: use the `America/New_York` time zone, skip weekends and holidays, run ingestion only around market hours, and move the morning report to 09:00 ET.
21. **(M)** Escape Telegram HTML, throttle alerts (digest or rate limit), and send SMTP through a thread or `aiosmtplib`.
22. **(M)** Backend and UI for: risk-limit editing (persisted in `UserConfig`, and never able to enable live), API-key status (booleans only), notification settings, Trades P&L and related sources, and broker order history.
23. **(L)** Build a real backtest. Replay the stored `AISignal`s or news against historical OHLCV. Use trading-day indexing, seeded reproducible runs, the actual strategy and risk code, and fees and slippage. Fix the yfinance MultiIndex handling and run it in a thread.
24. **(M/L)** Add real data sources in the order the owner chooses: SEC EDGAR, the chosen news API, an earnings calendar, OHLCV. Drop or authenticate Reddit and StockTwits.
25. **(M)** Add tests for every bug above. Add ruff, black and mypy configs, and a GitHub Actions CI that runs pytest and the frontend build.

**Phase 3: operate**

26. **(owner)** Run it on Alpaca paper for 1–3 months. Review the Signals, Trades and Logs pages each week. Measure hit rate and P&L after costs.
27. Only after that should live trading even be considered, as a separate, explicit decision with tiny limits. Check the regulatory side first. This is not financial advice.

---

## 8. What can be verified here

- **Python:** 3.13.18 is installed, but fastapi, sqlalchemy, pydantic-settings, aiosqlite, httpx, apscheduler, pytest-asyncio, yfinance and asyncpg are **not**. Running pytest needs `pip install -r backend/requirements.txt`, which requires the owner's yes.
  - `python3 -m py_compile` on every `.py` file passes. I removed the bytecode caches it created, so the clone is unchanged.
  - I ran the pure-stdlib `VerificationEngine` directly to confirm B1(b) and C6.
- **Python 3.13 compatibility of the pins:** I expect `asyncpg 0.30.0`, `pydantic 2.10.3` (pydantic-core 2.27), `sqlalchemy 2.0.36`, `aiosqlite 0.20`, `apscheduler 3.10.4`, `uvicorn[standard] 0.32.1`, `pytest 8.3.4` and `pytest-asyncio 0.24` to install on 3.13 (this is from my knowledge, not tested here).
  - The risk is in the unpinned `yfinance`, which pulls the latest pandas (3.x on this machine) and has MultiIndex/`float(Series)` changes. Pin `yfinance` and `pandas`.
  - The Docker image uses Python 3.11, which is fine.
- **Node:** 22.23 is installed, but there are no `node_modules` and no lockfile. `npm install && npm run build` needs the owner's yes. The build has never been verified.
- **Docker:** the CLI is present, but building pulls images (downloads), so I did not run it. The B3 Alembic failure is clear from reading the code.
- **Not verifiable without the owner's keys:** the OpenAI/LLM call, Alpaca paper, Telegram, SMTP, NewsAPI and Alpha Vantage. By instruction, no broker or market-data API was called during this review.

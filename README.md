# Why Did It Move? — Solana Token Move Agent

A conversational AI agent for Solana tokens that explains **why** a token pumped or dumped over a selected window. Rather than outputting an opaque summary, the agent exposes its **fetch plan** step-by-step before presenting a structured explanation card with price move, volume shift, Stochastic RSI state (before vs. after), BTC benchmark context, and a plain-language narrative.

> Built during the hackathon (Dec 1-15, 2026) for the **Long Tail CoinGecko × Superteam Hackathon (AI Agents Track)**.

## Architecture

The agent pipeline in `backend/agent.py` is split into four explicit stages:

1. `parse_question(q)` — extracts `{symbol, window}` from natural language (`SOL`, `ANSEM`; `today`/`24h`, `this week`/`7d`).
2. `plan(parsed)` — generates the ordered list of CoinGecko data fetches to display to the user.
3. `fetch(plan)` — computes the move live from CoinGecko Pro data via `backend/live_data.py`; the pre-computed mock snapshots in `data/mock.json` are served, marked `"CoinGecko API (mock fallback)"`, only when the live fetch fails entirely.
4. `explain(data)` — fills a plain-language explanation template directly from the returned data fields (no market math in the agent shell).

## Setup

```bash
# 1. Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Copy environment template and add your CoinGecko API key
cp .env.example .env
# Then edit .env so COINGECKO_API_KEY holds your own key
# (the shipped .env.example value is a placeholder only; never commit a real key).

# 4. Run the FastAPI server (serves both API and static frontend)
uvicorn backend.app:app --reload --port 8125
```

Open [http://localhost:8125](http://localhost:8125) in your browser. No frontend build step is required.

### API Endpoints

- `GET /api/health` — service status and attribution check.
- `POST /api/ask` — body `{"question": "Why did SOL move today?"}` returns the structured explanation JSON contract.

## How CoinGecko API is used

Each user question plans and executes four data retrieval steps backed by the **CoinGecko Pro API** (`https://pro-api.coingecko.com/api/v3`, authenticated via `COINGECKO_API_KEY` in `.env`). Data is computed **live** by `backend/live_data.py`; the snapshots in `data/mock.json` are a fallback, served and marked as mock only when the live fetch fails entirely:

1. **Token Price History (`market_chart`)** — retrieves the price series for the requested token, routed **by contract address** (coin-ID route for BTC/ETH), over the `24h` or `7d` window (hourly series: `days=2` or `days=7`) to determine start price, end price, and headline move %.
2. **Token Volume (`market_chart`)** — retrieves trading volume over the window; the volume change compares the total volume in the **second half of the window against the first half** of the same window.
3. **Momentum Indicator Layer (External Module)** — feeds the token's 365-day daily CoinGecko price history into a separate verified Stochastic RSI computation module to capture %K/%D state at window start vs. now.
4. **BTC Benchmark Context (`market_chart`)** — fetches Bitcoin price history over the identical window so the agent can distinguish token-specific moves from broad market drift.

## How Solana is used

Tokens are identified by their **Solana contract/mint addresses**, which route every CoinGecko query per token: each covered token is defined by its mint address, and that address keys the contract-address `market_chart` requests (BTC and ETH, which have no Solana mint, route by CoinGecko coin ID instead). That is the extent of the Solana integration — there is **no** wallet, payment, or on-chain program integration in this project.

## What was built during the hackathon (Dec 1–15, 2026)

- The FastAPI agent shell with its visible four-stage pipeline (parse → plan → fetch → explain), the plan-trace UI, and the dark-theme chat frontend.
- Live CoinGecko Pro wiring (`backend/live_data.py`): contract-address routing for the 17-coin watchlist, window move and volume computation, BTC benchmark, and Stoch RSI before/after from the verified engine vendored verbatim in this repo's `engine/` folder (imported, never re-implemented), with per-question caching and mock fallback.
- The template-based explanation renderer, which builds the narrative strictly from the returned data fields — relative move vs. the BTC benchmark and the Stoch RSI state at both ends of the window.

## Attribution & Disclaimer

**Data by CoinGecko.** All bundled sample figures in `data/mock.json` are mock data provided for scaffold verification.
# Gemini brief — "Why Did It Move?" agent (AI Agents track, Long Tail hackathon)

Generate a complete app scaffold. RULES:
1. Do NOT invent contract addresses, prices, or statistics — use ONLY the values in this brief.
2. Do NOT implement Stochastic RSI or market math. The agent's narrative is assembled from computed data fields supplied by a separate data layer; your job is the agent shell: question parsing, a visible plan of data fetches, the fetch layer (mock), and the explanation renderer that fills a template from data fields. All sample data labeled mock.
3. CoinGecko attribution ("Data by CoinGecko") wherever data is shown.
4. Dark theme, CoinGecko-green accent #97ce34, chat-style UI, no build step.

## Product
A conversational agent for Solana tokens: the user asks "Why did SOL pump today?" or "Why did ANSEM dump this week?" and the agent (a) shows its plan — the CoinGecko data fetches it is about to make, (b) makes them, and (c) answers with a structured explanation card: headline move % over the window, price from → to, volume change %, Stoch RSI state before vs after, the benchmark move (BTC over the same window) for market context, and a plain-language narrative assembled from those facts. The visible plan trace is a feature — judges should see the agent reason about which data to pull.

## Files to generate (complete, runnable)
- `backend/app.py` — FastAPI: POST /api/ask {"question": str} → explanation JSON in the contract below; GET /api/health; serves `frontend/` statically.
- `backend/agent.py` — the agent pipeline as separate functions: `parse_question(q)` → {symbol, window} (support the mock tokens and windows "today"/"24h", "this week"/"7d"); `plan(parsed)` → list of fetch step strings; `fetch(plan)` → data dict from `data/mock.json`; `explain(data)` → narrative string filled from the data fields via template. Keep each stage visibly separate.
- `frontend/index.html`, `frontend/app.js`, `frontend/styles.css` — chat UI: message list, input box, example question chips ("Why did SOL move today?", "Why did ANSEM dump this week?"), the plan trace rendered as steps while the answer loads, then the explanation card (move, window, volume, Stoch RSI before/after, benchmark, narrative), CoinGecko attribution footer.
- `data/mock.json` — the 2 worked examples below.
- `README.md` — what it is, setup steps, "How CoinGecko API is used", "Built during the hackathon (Dec 1–15, 2026)".
- `.env.example` — `COINGECKO_API_KEY=`
- `AGENTS.md` — note: scaffold generated with Google Gemini; data layer and Stoch RSI computation are separate verified modules integrated by the project owner.

## JSON contract (exact field names)
{"symbol","name","window","move_pct","price_from","price_to","volume_change_pct","stoch_before":{"k","d"},"stoch_after":{"k","d"},"benchmark":{"symbol","move_pct"},"narrative","plan_steps":["..."],"source","updated_at"}

## Mock examples (use verbatim)
- SOL, Solana, window "24h", move_pct +8.42, price_from 65.82, price_to 71.36, volume_change_pct +121.5, stoch_before 18.24/15.61, stoch_after 64.87/48.92, benchmark BTC +2.31, plan_steps ["Fetch SOL price history, 24h window (CoinGecko market_chart)", "Fetch SOL volume, 24h (CoinGecko market_chart)", "Compute Stoch RSI at window start and now", "Fetch BTC price history, same window, for market context"], narrative "SOL rose 8.42% in 24 hours on volume up 121.5%, outpacing Bitcoin's 2.31% gain over the same window, so most of the move is token-specific rather than market drift. Stoch RSI climbed from oversold (18.24) to mid-range (64.87) across the move — momentum built steadily rather than spiking at the top."
- ANSEM, Ansem, window "7d", move_pct -59.27, price_from 0.03979, price_to 0.01621, volume_change_pct +84.3, stoch_before 71.55/66.20, stoch_after 4.12/6.85, benchmark BTC -3.84, plan_steps ["Fetch ANSEM price history, 7d window (CoinGecko market_chart)", "Fetch ANSEM volume, 7d (CoinGecko market_chart)", "Compute Stoch RSI at window start and now", "Fetch BTC price history, same window, for market context"], narrative "ANSEM fell 59.27% over 7 days on volume up 84.3% while Bitcoin slipped only 3.84%, so this is a token-specific selloff, not a market-wide drop. Stoch RSI collapsed from 71.55 to deeply oversold at 4.12 — sellers exhausted into the low, but no reversal signal has printed yet."

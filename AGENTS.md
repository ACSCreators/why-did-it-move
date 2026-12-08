# AGENTS.md

- **Scaffold:** Generated with Google Gemini (FastAPI shell, visible plan-trace pipeline, dark-theme chat UI, and mock fixture wiring).
- **Data & Indicator Modules:** The live CoinGecko data layer and Stochastic RSI computation are separate, verified modules integrated by the project owner. No market math or indicator calculations live in this agent shell.
- **Attribution:** Display `"Data by CoinGecko"` wherever market data is shown, and keep sample fixtures labeled as mock.
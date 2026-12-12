"""Why Did It Move? — Agent pipeline shell.

Stages are kept explicitly separate. The fetch stage is live: it computes
from CoinGecko Pro data via backend/live_data.py (verified Stoch RSI engine,
vendored verbatim in this repo's engine/) and falls back to the data/mock.json snapshots —
marked as mock fallback — only when the live fetch fails entirely.
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MOCK_DATA_PATH = PROJECT_ROOT / "data" / "mock.json"

log = logging.getLogger("whydiditmove_agent")

# Alias (lowercase, word-boundary matched) -> canonical symbol. Covers the
# 19-coin watchlist (the original 14 plus ZEC, JTO, PYTH, and the BTC/ETH majors). Longer aliases are matched
# first so e.g. "solana" wins over "sol".
TOKEN_ALIASES: dict[str, str] = {
    "bitcoin": "BTC",
    "btc": "BTC",
    "ethereum": "ETH",
    "eth": "ETH",
    "solana": "SOL",
    "sol": "SOL",
    "hyperliquid": "HYPE",
    "hype": "HYPE",
    "pump.fun": "PUMP",
    "pumpfun": "PUMP",
    # NOTE: bare "pump" is deliberately NOT a lowercase alias — it is a verb
    # in this domain ("Why did DOGE pump today?"). The PUMP token is matched
    # via "pump.fun"/"pumpfun" here, or via $PUMP / PUMP in the raw-question
    # pass in parse_question.
    "cards": "CARDS",
    "ansem": "ANSEM",
    "cate": "CATE",
    "swordcat": "SWORDCAT",
    "acs": "ACS",
    "bp": "BP",
    "virtuals": "VIRTUAL",
    "virtual": "VIRTUAL",
    "kamino": "KMNO",
    "kmno": "KMNO",
    "jupiter": "JUP",
    "jup": "JUP",
    "meteora": "MET",
    "met": "MET",
    "jito": "JTO",
    "jto": "JTO",
    "pyth network": "PYTH",
    "pyth": "PYTH",
    "mihao": "MIHAO",
    "zcash": "ZEC",
    "zec": "ZEC",
}

SUPPORTED_SYMBOLS = [
    "HYPE", "PUMP", "CARDS", "ANSEM", "CATE", "SWORDCAT", "ACS", "BP",
    "SOL", "VIRTUAL", "KMNO", "JUP", "MET", "JTO", "PYTH", "MIHAO", "ZEC", "BTC", "ETH",
]

DEFAULT_WINDOW_BY_SYMBOL: dict[str, str] = {
    "SOL": "24h",
    "ANSEM": "7d",
}

WINDOW_PHRASES: dict[str, str] = {
    "24h": "in 24 hours",
    "7d": "over 7 days",
}


class AgentError(ValueError):
    """Raised when a question cannot be resolved against available data."""


# ---------------------------------------------------------------------------
# Stage 1: Question Parsing
# ---------------------------------------------------------------------------

def _guess_unsupported_token(q: str) -> str | None:
    """Best-effort extraction of the token a question asked about, so the
    refusal can name it: a $CASHTAG first, then an all-caps word that is
    not ordinary question vocabulary."""
    m = re.search(r"\$([A-Za-z0-9]{2,10})", q)
    if m:
        return m.group(1).upper()
    stopwords = {
        "WHY", "HOW", "DID", "DOES", "THE", "THIS", "WEEK", "TODAY",
        "MOVE", "MOVED", "PUMP", "PUMPED", "DUMP", "DUMPED", "UP", "DOWN",
    }
    for word in re.findall(r"\b[A-Z]{2,10}\b", q):
        if word not in stopwords:
            return word
    return None


def parse_question(q: str) -> dict[str, str]:
    """Parse a natural-language move question into {'symbol', 'window'}.

    Supports the 19-coin watchlist including ZEC, BTC and ETH (symbols and name aliases)
    and windows ('today' / '24h', 'this week' / '7d'). Unknown tokens raise
    an AgentError whose message states plainly that live data for that
    token is not available yet.
    """
    if not q or not q.strip():
        raise AgentError("Please ask about a token, e.g. 'Why did SOL move today?'")

    text = q.strip().lower()

    symbol: str | None = None
    # Pass 1: $CASHTAG or ALL-CAPS symbol in the raw question ("$JUP", "SOL").
    m = re.search(r"\$([A-Za-z0-9]{2,10})", q)
    if m and m.group(1).upper() in SUPPORTED_SYMBOLS:
        symbol = m.group(1).upper()
    if symbol is None:
        for word in re.findall(r"\b[A-Z]{2,10}\b", q):
            if word in SUPPORTED_SYMBOLS:
                symbol = word
                break
    # Pass 2: lowercase name/symbol aliases, longest first.
    if symbol is None:
        for alias, canonical in sorted(
            TOKEN_ALIASES.items(), key=lambda kv: len(kv[0]), reverse=True
        ):
            if re.search(rf"\b{re.escape(alias)}\b", text):
                symbol = canonical
                break

    if not symbol:
        guess = _guess_unsupported_token(q)
        coverage = ", ".join(SUPPORTED_SYMBOLS)
        if guess:
            raise AgentError(
                f"I don't have live data for {guess} yet. "
                f"Live coverage: {coverage}. Try one of those."
            )
        raise AgentError(
            f"I couldn't spot a token I cover in that question. "
            f"Live coverage: {coverage}. "
            "Try 'Why did SOL move today?' or 'Why did ANSEM dump this week?'."
        )

    if re.search(r"\b(this week|7d|7 days|past week|last week|week)\b", text):
        window = "7d"
    elif re.search(r"\b(today|24h|24 hours|24 hr|day)\b", text):
        window = "24h"
    else:
        window = DEFAULT_WINDOW_BY_SYMBOL.get(symbol, "24h")

    return {"symbol": symbol, "window": window}


# ---------------------------------------------------------------------------
# Stage 2: Fetch Plan Generation
# ---------------------------------------------------------------------------

def plan(parsed: dict[str, str]) -> list[str]:
    """Build the ordered, human-readable data fetch plan for the parsed intent."""
    symbol = parsed["symbol"]
    window = parsed["window"]

    return [
        f"Fetch {symbol} price history, {window} window (CoinGecko market_chart)",
        f"Fetch {symbol} volume, {window} (CoinGecko market_chart)",
        "Compute Stoch RSI at window start and now",
        "Fetch BTC price history, same window, for market context",
    ]


# ---------------------------------------------------------------------------
# Stage 3: Data Fetch Layer (Live CoinGecko Pro, mock fallback)
# ---------------------------------------------------------------------------

def _load_mock_store() -> dict[str, Any]:
    with MOCK_DATA_PATH.open("r", encoding="utf-8") as fh:
        payload = json.load(fh)
    return payload.get("examples", {})


def _fetch_mock_record(symbol: str, window: str) -> dict[str, Any] | None:
    """The original mock snapshot for (symbol, window), or None."""
    record = _load_mock_store().get(f"{symbol}:{window}")
    if record is None:
        return None
    # Return a fresh copy so downstream stages do not mutate cached state.
    return json.loads(json.dumps(record))


_live_data_module: Any = None
_live_data_unavailable = False


def _live_data():
    """Lazily import backend/live_data.py once. Returns None if the live
    layer cannot be imported (e.g. missing .env), so fetch() can fall back
    to mock snapshots instead of taking the whole agent down."""
    global _live_data_module, _live_data_unavailable
    if _live_data_module is not None:
        return _live_data_module
    if _live_data_unavailable:
        return None
    try:
        try:
            from backend import live_data
        except ImportError:  # Allows running from inside backend/
            import live_data
        _live_data_module = live_data
    except Exception as exc:
        log.warning("live data layer unavailable: %s", exc)
        _live_data_unavailable = True
        return None
    return _live_data_module


def fetch(plan_steps: list[str]) -> dict[str, Any]:
    """Execute the fetch plan against live CoinGecko Pro data.

    Reads the target symbol and window directly from step 1 of the plan so
    each stage remains decoupled. If the live fetch fails entirely, the
    mock snapshot for that token/window is served instead, marked with
    source "CoinGecko API (mock fallback)".
    """
    if not plan_steps:
        raise AgentError("Fetch plan is empty.")

    match = re.search(r"^Fetch\s+([A-Z0-9]+)\s+price history,\s+(\w+)\s+window", plan_steps[0])
    if not match:
        raise AgentError(f"Could not interpret fetch plan step: {plan_steps[0]}")

    symbol, window = match.group(1), match.group(2)

    live = _live_data()
    if live is not None:
        try:
            return live.compute_move(symbol, window)
        except Exception as exc:
            log.warning("live fetch failed for %s (%s): %s", symbol, window, exc)

    record = _fetch_mock_record(symbol, window)
    if record is not None:
        record["source"] = "CoinGecko API (mock fallback)"
        return record

    raise AgentError(
        f"Live data for {symbol} ({window}) is unavailable right now and no "
        "fallback snapshot exists for it. Please try again shortly."
    )


# ---------------------------------------------------------------------------
# Stage 4: Narrative Explanation Renderer (Template-Based, No Market Math)
# ---------------------------------------------------------------------------

def _fmt_num(value: float) -> str:
    """Format a pre-computed numeric field without altering its precision."""
    return f"{abs(value):g}" if abs(value) >= 100 else f"{abs(value):.2f}"


def _rsi_state(value: float) -> str:
    """Name a Stoch RSI %K value in words: oversold <20, overbought >80,
    otherwise mid-range."""
    if value < 20:
        return "oversold"
    if value > 80:
        return "overbought"
    return "mid-range"


def explain(data: dict[str, Any]) -> str:
    """Assemble a plain-language narrative strictly from pre-computed data fields.

    Handles rising/falling price against a rising/falling benchmark (so the
    token-specific vs market-drift call follows the relative sizes) and
    rising/falling Stoch RSI, naming the RSI state in words at both ends of
    the window. The two original mock narratives (SOL 24h up, ANSEM 7d
    down) reproduce verbatim — they are the regression fixtures.
    """
    symbol = data["symbol"]
    window_phrase = WINDOW_PHRASES.get(data["window"], f"over {data['window']}")

    move_pct = data["move_pct"]
    vol_pct = data["volume_change_pct"]
    bench_pct = data["benchmark"]["move_pct"]
    k_before = data["stoch_before"]["k"]
    k_after = data["stoch_after"]["k"]

    move_str = _fmt_num(move_pct)
    vol_str = f"{abs(vol_pct):g}"
    vol_dir = "up" if vol_pct >= 0 else "down"
    bench_str = _fmt_num(bench_pct)

    # --- Market clause: price direction x benchmark direction/size --------
    if move_pct >= 0:
        if bench_pct >= 0 and move_pct > bench_pct:
            market_clause = (
                f"{symbol} rose {move_str}% {window_phrase} on volume {vol_dir} {vol_str}%, "
                f"outpacing Bitcoin's {bench_str}% gain over the same window, "
                f"so most of the move is token-specific rather than market drift."
            )
        elif bench_pct >= 0:
            market_clause = (
                f"{symbol} rose {move_str}% {window_phrase} on volume {vol_dir} {vol_str}%, "
                f"trailing Bitcoin's {bench_str}% gain over the same window, "
                f"so the move is mostly market drift rather than token-specific strength."
            )
        else:
            market_clause = (
                f"{symbol} rose {move_str}% {window_phrase} on volume {vol_dir} {vol_str}% "
                f"while Bitcoin fell {bench_str}% over the same window, "
                f"so the move is token-specific strength against a falling market."
            )
    else:
        if bench_pct <= 0 and abs(move_pct) > abs(bench_pct):
            market_clause = (
                f"{symbol} fell {move_str}% {window_phrase} on volume {vol_dir} {vol_str}% "
                f"while Bitcoin slipped only {bench_str}%, "
                f"so this is a token-specific selloff, not a market-wide drop."
            )
        elif bench_pct <= 0:
            market_clause = (
                f"{symbol} fell {move_str}% {window_phrase} on volume {vol_dir} {vol_str}% "
                f"while Bitcoin fell {bench_str}% over the same window, "
                f"so this is a market-wide drop more than a token-specific selloff."
            )
        else:
            market_clause = (
                f"{symbol} fell {move_str}% {window_phrase} on volume {vol_dir} {vol_str}% "
                f"while Bitcoin gained {bench_str}% over the same window, "
                f"so this is a token-specific selloff against a rising market."
            )

    # --- Momentum clause: Stoch RSI direction, states named at both ends --
    if k_after > k_before:
        tail = {
            "oversold": "it is lifting off the lows, though it has not cleared oversold yet.",
            "mid-range": "momentum built steadily rather than spiking at the top.",
            "overbought": "momentum is now stretched — the easy part of the move may already be done.",
        }[_rsi_state(k_after)]
        momentum_clause = (
            f"Stoch RSI climbed from {_rsi_state(k_before)} ({k_before:.2f}) "
            f"to {_rsi_state(k_after)} ({k_after:.2f}) "
            f"across the move — {tail}"
        )
    elif k_after < k_before:
        if k_after < 20 and k_before >= 20:
            momentum_clause = (
                f"Stoch RSI collapsed from {k_before:.2f} to deeply oversold at {k_after:.2f} "
                f"— sellers exhausted into the low, but no reversal signal has printed yet."
            )
        elif k_after < 20:
            momentum_clause = (
                f"Stoch RSI slid deeper into oversold, from {k_before:.2f} to {k_after:.2f} "
                f"— sellers are still in control, and no reversal signal has printed yet."
            )
        else:
            momentum_clause = (
                f"Stoch RSI fell from {_rsi_state(k_before)} ({k_before:.2f}) "
                f"to {_rsi_state(k_after)} ({k_after:.2f}) "
                f"across the move — momentum cooled without reaching oversold."
            )
    else:
        momentum_clause = (
            f"Stoch RSI held at {_rsi_state(k_after)} ({k_after:.2f}) "
            f"across the move — momentum neither built nor faded."
        )

    return f"{market_clause} {momentum_clause}"


# ---------------------------------------------------------------------------
# Pipeline Orchestrator
# ---------------------------------------------------------------------------

def run_agent(question: str) -> dict[str, Any]:
    """Run all four visible stages and return the exact explanation JSON contract."""
    parsed = parse_question(question)
    plan_steps = plan(parsed)
    data = fetch(plan_steps)
    narrative = explain(data)

    return {
        "symbol": data["symbol"],
        "name": data["name"],
        "window": data["window"],
        "move_pct": data["move_pct"],
        "price_from": data["price_from"],
        "price_to": data["price_to"],
        "volume_change_pct": data["volume_change_pct"],
        "stoch_before": {
            "k": data["stoch_before"]["k"],
            "d": data["stoch_before"]["d"],
        },
        "stoch_after": {
            "k": data["stoch_after"]["k"],
            "d": data["stoch_after"]["d"],
        },
        "benchmark": {
            "symbol": data["benchmark"]["symbol"],
            "move_pct": data["benchmark"]["move_pct"],
        },
        "narrative": narrative,
        "plan_steps": plan_steps,
        "source": data["source"],
        "updated_at": data["updated_at"],
    }
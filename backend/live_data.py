"""Live CoinGecko Pro data layer for the Why Did It Move? agent.

Replaces the mock fetch behind agent.fetch(). Same approach as the
screener's engine_service.py: the CoinGecko API key is loaded from this
project's .env (never printed or logged) and the VERBATIM production Stoch
RSI engine (vendored verbatim copy at engine/stoch_engine.py in this repo,
imported, never re-implemented) is pointed at the Pro host with the
x-cg-pro-api-key header.

For a parsed {symbol, window} it computes, from CoinGecko market_chart data:
- move_pct / price_from / price_to over the window (hourly series: days=2
  for the 24h window, days=7 for the 7d window; price_from is the candle
  nearest the window start),
- volume_change_pct — DEFINITION: the sum of total_volumes traded in the
  SECOND half of the window divided by the sum in the FIRST half, minus 1,
  in percent. (The window is split at its midpoint timestamp; this compares
  recent trading intensity against the window's own first half.)
- stoch_before / stoch_after: daily Stoch RSI (%K/%D) from the 365-day
  daily series, packed at the candle nearest the window start vs the
  latest candle,
- benchmark: BTC's move_pct over the same window (for BTC itself the
  benchmark is its own move).

Results are cached per (symbol, window) for TTL_SECONDS. Failures raise
LiveDataError so the agent can fall back to its mock snapshots.
"""

import os
import datetime
import json
import logging
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
ENGINE_DIR = ROOT_DIR / "engine"
if str(ENGINE_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINE_DIR))

import stoch_engine  # noqa: E402
from stoch_engine import pack, stoch_rsi  # noqa: E402

log = logging.getLogger("whydiditmove_live_data")

PRO_BASE = "https://pro-api.coingecko.com/api/v3"
TTL_SECONDS = 600
NAME_TTL_SECONDS = 24 * 3600

# symbol -> ("contract", platform, address) | ("id", coin_id)
ROUTES = {
    "HYPE": ("contract", "solana-ecosystem", "98sMhvDwXj1RQi5c5Mndm3vPe9cBqPrbLaufMXFNMh5g"),
    "PUMP": ("contract", "solana-ecosystem", "pumpCmXqMfrsAkQ5r49WcJnRayYRqmXz6ae8H7H9Dfn"),
    "CARDS": ("contract", "solana-ecosystem", "CARDSccUMFKoPRZxt5vt3ksUbxEFEcnZ3H2pd3dKxYjp"),
    "ANSEM": ("contract", "solana-ecosystem", "9cRCn9rGT8V2imeM2BaKs13yhMEais3ruM3rPvTGpump"),
    "CATE": ("contract", "solana-ecosystem", "Ai66LHZG9MCzg1WKdawwqduVAXpNDUuV8M3uyq5ppump"),
    "SWORDCAT": ("contract", "solana-ecosystem", "5tCju6YNxHq5zrA6tGndr6F7TK42mpUFmeE31cSFpump"),
    "ACS": ("contract", "solana-ecosystem", "5MAYDfq5yxtudAhtfyuMBuHZjgAbaS9tbEyEQYAhDS5y"),
    "BP": ("contract", "solana-ecosystem", "BPxxfRCXkUVhig4HS1Lh7kZqV6SPJhzfEk4x6fVBjPCy"),
    "SOL": ("contract", "solana-ecosystem", "So11111111111111111111111111111111111111112"),
    "VIRTUAL": ("contract", "base", "0x0b3e328455c4059eeb9e3f84b5543f74e24e7e1b"),
    "KMNO": ("contract", "solana-ecosystem", "KMNo3nJsBXfcpJTVhZcXLW7RmTwTt4GVFE7suUBo9sS"),
    "JUP": ("contract", "solana-ecosystem", "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"),
    "MET": ("contract", "solana-ecosystem", "METvsvVRapdj9cFLzq4Tr43xK4tAjQfwX76z3n6mWQL"),
    "JTO": ("contract", "solana-ecosystem", "jtojtomepa8beP8AuQc6eXt5FriJwfFMwQx2v2f9mCL"),
    "PYTH": ("contract", "solana-ecosystem", "HZ1JovNiVvGrGNiiYvEozEVgZ58xaU3RKwX8eACQBCt3"),
    "MIHAO": ("contract", "solana-ecosystem", "4CxjZyMNoF1p6eXHXHv1TWpS2X47CuUmLwtGe18spump"),
    "ZEC": ("contract", "solana-ecosystem", "A7bdiYdS5GjqGFtxf17ppRHtDKPkkRqbKtR27dxvQXaS"),
    "BTC": ("id", "bitcoin"),
    "ETH": ("id", "ethereum"),
}

WINDOW_MS = {"24h": 86_400_000, "7d": 7 * 86_400_000}
WINDOW_DAYS_PARAM = {"24h": 2, "7d": 7}


class LiveDataError(RuntimeError):
    """Raised when live data cannot be produced for a token/window."""


def _load_api_key() -> str:
    from_env = os.environ.get("COINGECKO_API_KEY", "").strip()
    if from_env:
        return from_env
    env_path = ROOT_DIR / ".env"
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("COINGECKO_API_KEY="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise RuntimeError("COINGECKO_API_KEY not set (environment or .env)")


API_KEY = _load_api_key()


def _pro_get(url):
    """Same retry semantics as the engine's get(), plus the Pro key header."""
    for attempt in range(4):
        try:
            req = urllib.request.Request(
                url,
                headers={
                    "Accept": "application/json",
                    "User-Agent": "Mozilla/5.0",
                    "x-cg-pro-api-key": API_KEY,
                },
            )
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 3:
                time.sleep(10 * (attempt + 1))
                continue
            raise


# Point the verbatim engine functions at the Pro host + key.
stoch_engine.BASE = PRO_BASE
stoch_engine.get = _pro_get


def _market_chart(sym: str, days: int) -> dict:
    route = ROUTES[sym]
    if route[0] == "contract":
        _, platform, addr = route
        return stoch_engine.fetch_chart(platform, addr, sym, days)
    _, coin_id = route
    return _pro_get(f"{PRO_BASE}/coins/{coin_id}/market_chart?vs_currency=usd&days={days}")


# ---------------------------------------------------------------- names ----

_name_cache: dict[str, tuple[str, float]] = {}


def _fetch_name(sym: str) -> str:
    cached = _name_cache.get(sym)
    if cached and time.time() - cached[1] < NAME_TTL_SECONDS:
        return cached[0]
    name = sym
    route = ROUTES[sym]
    try:
        if route[0] == "contract":
            _, platform, addr = route
            try:
                meta = _pro_get(f"{PRO_BASE}/coins/{platform}/contract/{addr}")
            except urllib.error.HTTPError as e:
                if e.code == 404 and sym in stoch_engine.ID_FALLBACK:
                    meta = _pro_get(f"{PRO_BASE}/coins/{stoch_engine.ID_FALLBACK[sym]}")
                else:
                    raise
        else:
            meta = _pro_get(f"{PRO_BASE}/coins/{route[1]}")
        name = meta.get("name") or sym
    except Exception:
        pass
    _name_cache[sym] = (name, time.time())
    return name


# ------------------------------------------------------------- computing ----

def _window_move(prices: list, window_ms: int) -> tuple[float, float, float]:
    """(move_pct, price_from, price_to) — price_from is the candle nearest
    the window start (last timestamp minus the window length)."""
    last_ts, price_to = prices[-1]
    target = last_ts - window_ms
    _, price_from = min(prices, key=lambda x: abs(x[0] - target))
    move_pct = round((price_to / price_from - 1) * 100, 2)
    return move_pct, float(price_from), float(price_to)


def _volume_change_pct(volumes: list, window_ms: int) -> float:
    """Second-half vs first-half total volume within the window, in percent.

    The window is split at its midpoint timestamp; the sums of the hourly
    total_volumes on each side are compared. See module docstring.
    """
    last_ts = volumes[-1][0]
    start = last_ts - window_ms
    mid = start + window_ms / 2
    first = sum(v for ts, v in volumes if start <= ts < mid)
    second = sum(v for ts, v in volumes if mid <= ts <= last_ts)
    if first <= 0:
        return 0.0
    return round((second / first - 1) * 100, 2)


def _stoch_before_after(sym: str, window_ms: int) -> tuple[dict, dict]:
    """Daily Stoch RSI packed at the candle nearest the window start and at
    the latest candle, from the 365-day daily series."""
    data = _market_chart(sym, 365)
    prices = data["prices"]
    dates = [datetime.datetime.utcfromtimestamp(ms / 1000).strftime("%Y-%m-%d") for ms, _ in prices]
    closes = [float(p) for _, p in prices]
    _, K, D = stoch_rsi(closes)
    last = len(closes) - 1
    target = prices[-1][0] - window_ms
    before_idx = min(range(len(prices)), key=lambda i: abs(prices[i][0] - target))
    after = pack(closes, K, D, dates, last)
    before = pack(closes, K, D, dates, before_idx)
    if before["K"] is None or before["D"] is None or after["K"] is None or after["D"] is None:
        raise LiveDataError(
            f"Not enough daily history to compute Stoch RSI for {sym} over this window"
        )
    return {"k": before["K"], "d": before["D"]}, {"k": after["K"], "d": after["D"]}


def _compute_move(sym: str, window: str) -> dict:
    if sym not in ROUTES:
        raise LiveDataError(f"No live route for {sym}")
    if window not in WINDOW_MS:
        raise LiveDataError(f"Unsupported window {window}")
    window_ms = WINDOW_MS[window]
    days_param = WINDOW_DAYS_PARAM[window]

    chart = _market_chart(sym, days_param)
    prices = chart["prices"]
    volumes = chart.get("total_volumes") or []
    if len(prices) < 2 or not volumes:
        raise LiveDataError(f"CoinGecko returned too little window data for {sym}")
    move_pct, price_from, price_to = _window_move(prices, window_ms)
    volume_change_pct = _volume_change_pct(volumes, window_ms)

    if sym == "BTC":
        bench_move = move_pct
    else:
        btc_chart = _market_chart("BTC", days_param)
        bench_move, _, _ = _window_move(btc_chart["prices"], window_ms)

    stoch_before, stoch_after = _stoch_before_after(sym, window_ms)

    return {
        "symbol": sym,
        "name": _fetch_name(sym),
        "window": window,
        "move_pct": move_pct,
        "price_from": price_from,
        "price_to": price_to,
        "volume_change_pct": volume_change_pct,
        "stoch_before": stoch_before,
        "stoch_after": stoch_after,
        "benchmark": {"symbol": "BTC", "move_pct": bench_move},
        "source": "CoinGecko API (live)",
        "updated_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


# ---------------------------------------------------------------- cache ----

_cache: dict[tuple[str, str], tuple[float, dict]] = {}


def compute_move(sym: str, window: str) -> dict:
    """Live move record for (symbol, window), cached for TTL_SECONDS.

    Raises LiveDataError (or the underlying fetch error) when live data
    cannot be produced and no cached record exists.
    """
    key = (sym, window)
    now = time.time()
    entry = _cache.get(key)
    if entry and now - entry[0] < TTL_SECONDS:
        return entry[1]
    try:
        record = _compute_move(sym, window)
    except Exception:
        if entry:
            log.warning("live refresh failed for %s %s; serving cached record", sym, window)
            return entry[1]
        raise
    _cache[key] = (now, record)
    return record

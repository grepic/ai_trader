"""
Real-time and historical price feed via yfinance.

Uses a simple in-memory cache (TTL=5min) to avoid hammering the API.
Falls back silently — callers must handle None return values.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any

logger = logging.getLogger(__name__)

# In-memory cache: ticker → (price, fetched_at)
_live_cache: dict[str, tuple[float, datetime]] = {}
_LIVE_TTL = timedelta(minutes=5)


async def get_live_price(ticker: str) -> float | None:
    """Fetch latest trade price for a ticker. Returns None on failure."""
    ticker = ticker.upper()
    now = datetime.now(timezone.utc)

    cached = _live_cache.get(ticker)
    if cached and (now - cached[1]) < _LIVE_TTL:
        return cached[0]

    loop = asyncio.get_event_loop()
    price = await loop.run_in_executor(None, _fetch_live_sync, ticker)
    if price and price > 0:
        _live_cache[ticker] = (price, now)
    return price


def _fetch_live_sync(ticker: str) -> float | None:
    try:
        import yfinance as yf
        t = yf.Ticker(ticker)
        price = t.fast_info.last_price
        if price and float(price) > 0:
            return float(price)
        # Fallback: recent 1-minute bars
        data = yf.download(ticker, period="1d", interval="1m", progress=False, auto_adjust=True)
        closes = _column(data, "Close", ticker)
        if closes:
            return closes[-1]
    except Exception as e:
        logger.debug("yfinance live price failed for %s: %s", ticker, e)
    return None


async def get_historical_prices(
    ticker: str, start: date, end: date
) -> list[float] | None:
    """
    Fetch daily closing prices from yfinance.
    Returns list ordered oldest→newest, or None on failure.
    """
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, _fetch_historical_sync, ticker, start, end)


def _column(data: Any, field: str, ticker: str) -> list[float]:
    """
    Return one OHLCV column as a list of floats.

    yfinance >= 0.2.48 returns MultiIndex columns like ("Close", "AAPL") even for
    a single ticker, while older versions return a flat "Close" column. Handle both.
    """
    if data is None or getattr(data, "empty", True) or field not in data.columns.get_level_values(0):
        return []
    col = data[field]
    if hasattr(col, "columns"):  # DataFrame -> MultiIndex case
        col = col[ticker] if ticker in col.columns else col.iloc[:, 0]
    return [float(v) for v in col.tolist() if v == v]  # drop NaN


@dataclass(frozen=True)
class DailyBar:
    day: date
    close: float
    volume: float


def _fetch_bars_sync(ticker: str, start: date, end: date) -> list[DailyBar] | None:
    """Daily bars (trading days only, with real dates). None on failure."""
    try:
        import yfinance as yf
        # Extra day buffer so end date is inclusive
        end_buf = (end + timedelta(days=2)).isoformat()
        data = yf.download(
            ticker,
            start=start.isoformat(),
            end=end_buf,
            interval="1d",
            progress=False,
            auto_adjust=True,
        )
        if data is None or data.empty or len(data) < 2:
            logger.warning("yfinance: no data for %s (%s – %s)", ticker, start, end)
            return None
        closes = _column(data, "Close", ticker)
        volumes = _column(data, "Volume", ticker) or [0.0] * len(closes)
        days = [d.date() if hasattr(d, "date") else d for d in data.index]
        if len(closes) != len(days):
            # NaN rows were dropped from closes; fall back to positional zip
            days = days[: len(closes)]
        if len(volumes) != len(closes):
            volumes = [0.0] * len(closes)
        bars = [DailyBar(day=d, close=c, volume=v) for d, c, v in zip(days, closes, volumes)]
        return bars if len(bars) >= 2 else None
    except Exception as e:
        logger.warning("yfinance historical failed for %s: %s", ticker, e)
        return None


def _fetch_historical_sync(ticker: str, start: date, end: date) -> list[float] | None:
    """Closing prices only (oldest → newest). None on failure."""
    bars = _fetch_bars_sync(ticker, start, end)
    return [b.close for b in bars] if bars else None


async def get_live_conditions(ticker: str):
    """Day move and relative volume from Yahoo (no bid/ask spread available)."""
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, _fetch_conditions_sync, ticker.upper())


def _fetch_conditions_sync(ticker: str):
    from app.services.market_data.market_hours import relative_volume
    from app.services.risk.engine import MarketConditions

    try:
        import yfinance as yf
        info = yf.Ticker(ticker).fast_info
        last = float(info.last_price or 0)
        prev = float(info.previous_close or 0)
        vol = float(info.last_volume or 0)
        avg = float(info.ten_day_average_volume or 0)
        if last <= 0 or prev <= 0:
            return None
        return MarketConditions(
            spread_pct=None,
            day_change_pct=round((last / prev - 1) * 100, 3),
            relative_volume=relative_volume(vol, avg),
            source="yfinance",
        )
    except Exception as e:
        logger.debug("yfinance conditions failed for %s: %s", ticker, e)
        return None


def invalidate_cache(ticker: str | None = None) -> None:
    """Clear price cache. Pass None to clear all."""
    if ticker:
        _live_cache.pop(ticker.upper(), None)
    else:
        _live_cache.clear()

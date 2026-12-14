"""Backtesting engine.

Two honest modes, reported in the result:

* ``stored_signals`` — replays AI signals the bot really produced (from the
  database) over historical daily prices, using the same strategy filter,
  confidence threshold, position cap, stop-loss and take-profit as live trading.
* ``price_volume_proxy`` — when there are no stored signals for the period,
  historical news is not available, so a news-like event is approximated by a
  strong daily move on unusually high volume (the same price/volume
  confirmation the live risk engine requires). This tests the exit and sizing
  rules, not the AI.

Prices come from Yahoo Finance (``data_source = "yfinance"``) or, when that is
not reachable, from a deterministic synthetic random walk (``"synthetic"``).
Only trading days are simulated. Entries and exits happen at the daily close.
"""

from __future__ import annotations

import hashlib
import logging
import math
import random
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class BacktestTrade:
    ticker: str
    entry_date: str
    exit_date: str
    entry_price: float
    exit_price: float
    quantity: float
    side: str  # buy
    pnl: float
    pnl_pct: float
    signal_confidence: float
    exit_reason: str = ""


@dataclass
class HistoricalSignal:
    """A signal to replay: day it became known, ticker, action and confidence."""
    day: date
    ticker: str
    action: str  # BUY | SELL
    confidence: float
    size_multiplier: float = 1.0


@dataclass
class _Bar:
    day: date
    close: float
    volume: float


_SEED_PRICES = {
    "AAPL": 170.0, "TSLA": 200.0, "NVDA": 450.0, "MSFT": 400.0,
    "GOOGL": 150.0, "AMZN": 180.0, "META": 480.0, "SPY": 490.0, "QQQ": 420.0,
}


class BacktestEngine:
    def __init__(
        self,
        max_trade_size_usd: float | None = None,
        stop_loss_pct: float | None = None,
        take_profit_pct: float | None = None,
        max_holding_days: int = 10,
        proxy_move_pct: float = 2.0,
        proxy_volume_ratio: float = 1.5,
    ) -> None:
        from app.config import get_settings

        s = get_settings()
        self.max_trade_size_usd = max_trade_size_usd if max_trade_size_usd is not None else s.max_trade_size_usd
        self.stop_loss_pct = stop_loss_pct if stop_loss_pct is not None else s.stop_loss_pct
        self.take_profit_pct = take_profit_pct if take_profit_pct is not None else s.take_profit_pct
        self.min_confidence = s.min_confidence_to_trade
        self.max_open_positions = s.max_open_positions
        self.max_holding_days = max_holding_days
        self.proxy_move_pct = proxy_move_pct
        self.proxy_volume_ratio = proxy_volume_ratio

    # ------------------------------------------------------------------
    def run(
        self,
        tickers: list[str],
        start_date: str,
        end_date: str,
        initial_capital: float = 10_000.0,
        strategy: str = "news_momentum",
        signals: list[HistoricalSignal] | None = None,
    ) -> dict[str, Any]:
        start = date.fromisoformat(start_date)
        end = date.fromisoformat(end_date)
        if (end - start).days < 1:
            raise ValueError("end_date must be after start_date")
        tickers = [t.upper() for t in tickers]

        # 1. Price data (+20 trading days before start for the volume average)
        data_sources: set[str] = set()
        bars: dict[str, list[_Bar]] = {}
        for t in tickers:
            series, src = self._get_bars(t, start - timedelta(days=35), end)
            bars[t] = series
            data_sources.add(src)

        # 2. Entry signals per (day, ticker)
        if signals:
            mode = "stored_signals"
            entries: dict[tuple[date, str], HistoricalSignal] = {}
            exits: set[tuple[date, str]] = set()
            for sig in signals:
                if sig.ticker.upper() not in bars:
                    continue
                day = self._next_trading_day(bars[sig.ticker.upper()], sig.day)
                if day is None:
                    continue
                key = (day, sig.ticker.upper())
                if sig.action == "BUY" and sig.confidence >= self.min_confidence:
                    entries.setdefault(key, sig)
                elif sig.action == "SELL":
                    exits.add(key)
        else:
            mode = "price_volume_proxy"
            entries, exits = self._proxy_signals(bars, start), set()

        # 3. Portfolio simulation over the union of trading days
        all_days = sorted({b.day for series in bars.values() for b in series if start <= b.day <= end})
        close_on = {t: {b.day: b.close for b in series} for t, series in bars.items()}
        last_close: dict[str, float] = {}
        cash = initial_capital
        open_pos: dict[str, dict[str, Any]] = {}
        trades: list[BacktestTrade] = []
        equity_curve: list[dict[str, Any]] = []
        max_equity = initial_capital
        max_drawdown = 0.0
        daily_returns: list[float] = []
        prev_equity = initial_capital

        def _close(ticker: str, day: date, price: float, reason: str) -> None:
            nonlocal cash
            p = open_pos.pop(ticker)
            pnl = (price - p["entry_price"]) * p["qty"]
            cash += p["qty"] * price
            trades.append(BacktestTrade(
                ticker=ticker,
                entry_date=p["entry_date"].isoformat(),
                exit_date=day.isoformat(),
                entry_price=round(p["entry_price"], 4),
                exit_price=round(price, 4),
                quantity=round(p["qty"], 6),
                side="buy",
                pnl=round(pnl, 2),
                pnl_pct=round((price / p["entry_price"] - 1) * 100, 2),
                signal_confidence=p["confidence"],
                exit_reason=reason,
            ))

        for day in all_days:
            for t in tickers:
                if day in close_on[t]:
                    last_close[t] = close_on[t][day]

            # Exits first (stop-loss, take-profit, SELL signal, time stop)
            for t in list(open_pos):
                price = close_on[t].get(day)
                if price is None:
                    continue
                p = open_pos[t]
                change = (price / p["entry_price"] - 1) * 100
                held_days = sum(1 for d in close_on[t] if p["entry_date"] < d <= day)
                if change <= -self.stop_loss_pct:
                    _close(t, day, price, "stop_loss")
                elif change >= self.take_profit_pct:
                    _close(t, day, price, "take_profit")
                elif (day, t) in exits:
                    _close(t, day, price, "sell_signal")
                elif held_days >= self.max_holding_days:
                    _close(t, day, price, "time_stop")

            # Entries
            for t in tickers:
                sig = entries.get((day, t))
                price = close_on[t].get(day)
                if not sig or price is None or t in open_pos or len(open_pos) >= self.max_open_positions:
                    continue
                multiplier = max(0.0, min(sig.size_multiplier, 1.0))
                spend = min(self.max_trade_size_usd, cash * 0.10) * multiplier
                if spend < 1.0:
                    continue
                qty = spend / price
                cash -= spend
                open_pos[t] = {"qty": qty, "entry_price": price, "entry_date": day, "confidence": sig.confidence}

            equity = cash + sum(p["qty"] * last_close.get(t, p["entry_price"]) for t, p in open_pos.items())
            equity_curve.append({"date": day.isoformat(), "equity": round(equity, 2)})
            max_equity = max(max_equity, equity)
            max_drawdown = max(max_drawdown, (max_equity - equity) / max_equity * 100 if max_equity else 0)
            daily_returns.append(equity / prev_equity - 1 if prev_equity else 0.0)
            prev_equity = equity

        # Close what is still open at the last available price
        if all_days:
            for t in list(open_pos):
                _close(t, all_days[-1], last_close.get(t, open_pos[t]["entry_price"]), "end_of_test")
        final_capital = cash
        if equity_curve:
            equity_curve[-1]["equity"] = round(final_capital, 2)
        else:
            equity_curve.append({"date": start.isoformat(), "equity": round(final_capital, 2)})

        # 4. Metrics
        wins = [t for t in trades if t.pnl > 0]
        losses = [t for t in trades if t.pnl <= 0]
        total_return = (final_capital - initial_capital) / initial_capital * 100
        if len(daily_returns) > 1:
            mean_r = sum(daily_returns) / len(daily_returns)
            var = sum((r - mean_r) ** 2 for r in daily_returns) / (len(daily_returns) - 1)
            sharpe = (mean_r / math.sqrt(var)) * math.sqrt(252) if var > 0 else 0.0
        else:
            sharpe = 0.0
        best = max(trades, key=lambda t: t.pnl, default=None)
        worst = min(trades, key=lambda t: t.pnl, default=None)

        return {
            "strategy": strategy,
            "tickers": tickers,
            "start_date": start_date,
            "end_date": end_date,
            "initial_capital": initial_capital,
            "final_capital": round(final_capital, 2),
            "total_return_pct": round(total_return, 2),
            "win_rate_pct": round(len(wins) / len(trades) * 100, 1) if trades else 0.0,
            "max_drawdown_pct": round(max_drawdown, 2),
            "avg_win": round(sum(t.pnl for t in wins) / len(wins), 2) if wins else 0.0,
            "avg_loss": round(sum(t.pnl for t in losses) / len(losses), 2) if losses else 0.0,
            "sharpe_ratio": round(sharpe, 2),
            "total_trades": len(trades),
            "winning_trades": len(wins),
            "losing_trades": len(losses),
            "best_trade": {"ticker": best.ticker, "pnl": round(best.pnl, 2), "date": best.exit_date} if best else None,
            "worst_trade": {"ticker": worst.ticker, "pnl": round(worst.pnl, 2), "date": worst.exit_date} if worst else None,
            "equity_curve": equity_curve[-250:],
            "signal_mode": mode,
            "data_source": "+".join(sorted(data_sources)),
            "trades": [t.__dict__ for t in trades[-100:]],
            "notes": self._notes(mode, data_sources),
        }

    # ------------------------------------------------------------------
    def _notes(self, mode: str, sources: set[str]) -> list[str]:
        notes = [
            f"Position size: min(${self.max_trade_size_usd:g}, 10% of cash); "
            f"stop-loss {self.stop_loss_pct:g}%, take-profit {self.take_profit_pct:g}%, "
            f"max {self.max_holding_days} trading days per trade.",
            "Fills at the daily close, no commissions or slippage.",
        ]
        if mode == "price_volume_proxy":
            notes.append(
                "No stored AI signals in this period: entries use a price/volume proxy "
                f"(day move >= +{self.proxy_move_pct:g}% on >= {self.proxy_volume_ratio:g}x average volume). "
                "This tests exits and sizing, not the news analysis."
            )
        if "synthetic" in sources:
            notes.append("Historical prices were not available for some tickers: SYNTHETIC prices used. Results are illustrative only.")
        return notes

    @staticmethod
    def _next_trading_day(series: list[_Bar], day: date) -> date | None:
        for b in series:
            if b.day >= day:
                return b.day
        return None

    def _proxy_signals(self, bars: dict[str, list[_Bar]], start: date) -> dict[tuple[date, str], HistoricalSignal]:
        entries: dict[tuple[date, str], HistoricalSignal] = {}
        for t, series in bars.items():
            for i in range(20, len(series)):
                b, prev = series[i], series[i - 1]
                if b.day < start or prev.close <= 0:
                    continue
                avg_vol = sum(x.volume for x in series[i - 20:i]) / 20
                move = (b.close / prev.close - 1) * 100
                if avg_vol > 0 and move >= self.proxy_move_pct and b.volume >= avg_vol * self.proxy_volume_ratio:
                    entries[(b.day, t)] = HistoricalSignal(b.day, t, "BUY", 80.0)
        return entries

    def _get_bars(self, ticker: str, start: date, end: date) -> tuple[list[_Bar], str]:
        try:
            from app.services.market_data.price_feed import _fetch_bars_sync

            real = _fetch_bars_sync(ticker, start, end)
            if real and len(real) >= 2:
                logger.info("Backtest using yfinance data for %s (%d days)", ticker, len(real))
                return [_Bar(b.day, b.close, b.volume) for b in real], "yfinance"
        except Exception as e:
            logger.debug("yfinance unavailable for %s: %s", ticker, e)
        return self._synthetic_bars(ticker, start, end), "synthetic"

    # Kept for backwards compatibility (older callers / tests)
    def _get_price_series(self, ticker: str, start: date, days: int) -> list[float]:
        series, _ = self._get_bars(ticker, start, start + timedelta(days=days))
        return [b.close for b in series]

    @staticmethod
    def _synthetic_bars(ticker: str, start: date, end: date) -> list[_Bar]:
        """Deterministic synthetic walk on weekdays (same input -> same output)."""
        seed = int(hashlib.sha256(f"{ticker}|{start.isoformat()}".encode()).hexdigest()[:12], 16)
        rng = random.Random(seed)
        price = _SEED_PRICES.get(ticker.upper(), 100.0)
        base_vol = 5_000_000.0
        out: list[_Bar] = []
        day = start
        while day <= end:
            if day.weekday() < 5:
                change = rng.gauss(0.0005, 0.018)
                price = round(price * (1 + change), 2)
                # Volume rises on big moves, like real markets
                vol = base_vol * rng.uniform(0.7, 1.3) * (1 + abs(change) * 40)
                out.append(_Bar(day, price, round(vol)))
            day += timedelta(days=1)
        return out

"""Risk Management Engine — all trading decisions must pass through this."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import TYPE_CHECKING

from app.config import get_settings
from app.schemas.core import AISignalOut

if TYPE_CHECKING:
    from app.services.broker.base import BrokerClient

logger = logging.getLogger(__name__)


@dataclass
class MarketConditions:
    """Live market facts used for confirmation, liquidity and volatility checks.

    Any field may be None when the data source cannot provide it.
    """
    spread_pct: float | None = None  # (ask - bid) / mid * 100
    day_change_pct: float | None = None  # % move vs previous close
    relative_volume: float | None = None  # today's volume vs normal pace (1.0 = normal)
    source: str = "unknown"


@dataclass
class RiskCheckResult:
    passed: bool
    reasons: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    suggested_quantity: float | None = None
    suggested_stop_loss: float | None = None
    suggested_take_profit: float | None = None

    @property
    def notes(self) -> str:
        return "; ".join(self.reasons + self.warnings)


class RiskEngine:
    """
    Deterministic risk gate that all trade decisions must pass.

    One shared instance is used by the API and the scheduler (see
    app.services.risk.state). Pause/emergency stop are persisted in the
    database; daily counters are recalculated from order history.
    """

    def __init__(self, broker: "BrokerClient | None" = None):
        self._settings = get_settings()
        self._broker = broker
        self._bot_running: bool = True
        self._emergency_stopped: bool = False
        self._manual_paused: bool = False
        self._daily_loss_usd: float = 0.0
        self._daily_realized_pnl: float = 0.0
        self._trades_today: int = 0
        self._trades_per_ticker_today: dict[str, int] = {}
        self._last_trade_date: date = date.today()
        self._cooldown_until: dict[str, datetime] = {}

    # ------------------------------------------------------------------
    # Bot control
    # ------------------------------------------------------------------

    def pause(self) -> None:
        self._manual_paused = True
        logger.warning("Bot manually PAUSED")

    def resume(self) -> None:
        if self._emergency_stopped:
            logger.error("Cannot resume — emergency stop is active")
            return
        self._manual_paused = False
        logger.info("Bot RESUMED")

    def emergency_stop(self) -> None:
        self._emergency_stopped = True
        self._bot_running = False
        logger.critical("EMERGENCY STOP activated")

    def reset_emergency_stop(self) -> None:
        """Only call this after human review."""
        self._emergency_stopped = False
        self._bot_running = True
        logger.warning("Emergency stop RESET — trading re-enabled")

    # ------------------------------------------------------------------
    # Daily state management
    # ------------------------------------------------------------------

    def _maybe_reset_daily_counters(self) -> None:
        today = date.today()
        if today != self._last_trade_date:
            self._daily_loss_usd = 0.0
            self._daily_realized_pnl = 0.0
            self._trades_today = 0
            self._trades_per_ticker_today = {}
            self._last_trade_date = today

    def record_trade_result(self, ticker: str, pnl: float) -> None:
        """Add one closed trade's result (used by tests and as a fallback)."""
        self._maybe_reset_daily_counters()
        self._daily_realized_pnl += pnl
        self._daily_loss_usd = max(0.0, -self._daily_realized_pnl)
        self._trades_today += 1
        self._trades_per_ticker_today[ticker] = (
            self._trades_per_ticker_today.get(ticker, 0) + 1
        )

    def sync_daily_stats(
        self,
        realized_pnl_today: float,
        trades_today: int,
        trades_per_ticker_today: dict[str, int],
    ) -> None:
        """
        Replace today's counters with values recalculated from the order history
        in the database. This is the source of truth: it survives restarts and
        includes stop-loss/take-profit exits and manual closes.
        """
        self._maybe_reset_daily_counters()
        self._daily_realized_pnl = realized_pnl_today
        self._daily_loss_usd = max(0.0, -realized_pnl_today)
        self._trades_today = trades_today
        self._trades_per_ticker_today = dict(trades_per_ticker_today)

    # ------------------------------------------------------------------
    # Persistence of manual controls (pause / emergency stop)
    # ------------------------------------------------------------------

    def export_control_state(self) -> dict:
        return {
            "emergency_stopped": self._emergency_stopped,
            "manual_paused": self._manual_paused,
        }

    def import_control_state(self, state: dict) -> None:
        self._emergency_stopped = bool(state.get("emergency_stopped", False))
        self._manual_paused = bool(state.get("manual_paused", False))
        self._bot_running = not self._emergency_stopped

    def note_entry(self, ticker: str) -> None:
        """Count a new entry immediately (before the next sync from the database)."""
        self._maybe_reset_daily_counters()
        self._trades_today += 1
        self._trades_per_ticker_today[ticker] = self._trades_per_ticker_today.get(ticker, 0) + 1

    def set_cooldown(self, ticker: str, seconds: int = 300) -> None:
        """Prevent trading a ticker for `seconds` after a trade."""
        from datetime import timedelta
        self._cooldown_until[ticker] = datetime.now(timezone.utc) + timedelta(seconds=seconds)

    # ------------------------------------------------------------------
    # Main risk check
    # ------------------------------------------------------------------

    async def check_trade(
        self,
        signal: AISignalOut,
        current_price: float,
        account_cash: float,
        open_position_count: int,
        market_open: bool,
        size_multiplier: float = 1.0,
        held_quantity: float = 0.0,
        held_market_value: float = 0.0,
        market: MarketConditions | None = None,
        account_status: str = "ACTIVE",
    ) -> RiskCheckResult:
        """Run all risk checks. Returns RiskCheckResult with passed=True only if safe to trade.

        BUY opens or adds to a long position. SELL only closes a position that is
        actually held (it never opens a short).
        """
        self._maybe_reset_daily_counters()
        s = self._settings
        result = RiskCheckResult(passed=True)
        action = signal.trade_decision
        is_exit = action == "SELL"

        # 1. Emergency stop / pause
        if self._emergency_stopped:
            result.passed = False
            result.reasons.append("Emergency stop is active")
            return result

        if self._manual_paused:
            result.passed = False
            result.reasons.append("Bot is manually paused")
            return result

        # 2. Paper mode safety
        if not s.is_paper_mode and not s.real_trading_enabled:
            result.passed = False
            result.reasons.append("Real trading not explicitly enabled")
            return result

        # 2b. Broker account must be healthy
        if account_status and account_status.upper() != "ACTIVE":
            result.passed = False
            result.reasons.append(f"Broker account status is {account_status}")
            return result

        # 3. Market must be open
        if not market_open:
            result.passed = False
            result.reasons.append("Market is closed")
            return result

        # 4. Ticker in watchlist check is done upstream; we trust the signal here

        # 5. Confidence threshold
        if signal.confidence < s.min_confidence_to_trade:
            result.passed = False
            result.reasons.append(
                f"Signal confidence {signal.confidence:.1f} < threshold {s.min_confidence_to_trade}"
            )

        # 6. Risk level gate
        if signal.risk_level == "extreme":
            result.passed = False
            result.reasons.append("Risk level is EXTREME — trade blocked")

        # 7. Shorting / options check
        if action in ("SHORT", "COVER") and not s.allow_shorting:
            result.passed = False
            result.reasons.append("Shorting is disabled in config")
        if action not in ("BUY", "SELL", "SHORT", "COVER"):
            result.passed = False
            result.reasons.append(f"Action {action} is not a trade")

        # 7b. SELL must close an existing long position
        if is_exit and held_quantity <= 0:
            result.passed = False
            result.reasons.append(
                f"No open {signal.ticker} position to sell (selling without a position would open a short)"
            )

        # 8. Daily loss limit (new entries only; exits always allowed to reduce risk)
        if not is_exit and self._daily_loss_usd >= s.max_daily_loss_usd:
            result.passed = False
            result.reasons.append(
                f"Daily loss limit reached: ${self._daily_loss_usd:.2f} >= ${s.max_daily_loss_usd}"
            )

        # 9. Max open positions (only a new ticker opens a new position)
        if action == "BUY" and held_quantity <= 0 and open_position_count >= s.max_open_positions:
            result.passed = False
            result.reasons.append(
                f"Max open positions reached: {open_position_count}/{s.max_open_positions}"
            )

        # 10. Max trades per day / per ticker per day
        if not is_exit:
            if self._trades_today >= s.max_trades_per_day:
                result.passed = False
                result.reasons.append(f"Max trades today: {self._trades_today}/{s.max_trades_per_day}")
            ticker_trades = self._trades_per_ticker_today.get(signal.ticker, 0)
            if ticker_trades >= s.max_trades_per_ticker_per_day:
                result.passed = False
                result.reasons.append(
                    f"Max trades for {signal.ticker} today: {ticker_trades}/{s.max_trades_per_ticker_per_day}"
                )

        # 11. Cooldown check
        cooldown = self._cooldown_until.get(signal.ticker)
        if not is_exit and cooldown and datetime.now(timezone.utc) < cooldown:
            result.passed = False
            result.reasons.append(
                f"{signal.ticker} in cooldown until {cooldown.strftime('%H:%M:%S UTC')}"
            )

        # 12. Liquidity, volatility and price/volume confirmation
        if market is not None:
            if market.spread_pct is not None and market.spread_pct > s.max_spread_pct:
                result.passed = False
                result.reasons.append(
                    f"Spread too wide: {market.spread_pct:.2f}% > {s.max_spread_pct}%"
                )
            if (
                not is_exit
                and market.day_change_pct is not None
                and abs(market.day_change_pct) > s.extreme_volatility_pct
                and not s.allow_extreme_volatility
            ):
                result.passed = False
                result.reasons.append(
                    f"Extreme volatility: {market.day_change_pct:+.1f}% today (limit ±{s.extreme_volatility_pct}%)"
                )
        if action == "BUY" and s.require_price_volume_confirmation:
            if market is None or market.day_change_pct is None or market.relative_volume is None:
                result.passed = False
                result.reasons.append("No price/volume data to confirm the move")
            else:
                if market.day_change_pct <= 0:
                    result.passed = False
                    result.reasons.append(
                        f"Price does not confirm BUY: {market.day_change_pct:+.2f}% today"
                    )
                if market.relative_volume < s.min_relative_volume:
                    result.passed = False
                    result.reasons.append(
                        f"Volume does not confirm: {market.relative_volume:.2f}x normal "
                        f"(need {s.min_relative_volume}x)"
                    )

        # 13. Price sanity (no penny stocks)
        if current_price <= 0:
            result.passed = False
            result.reasons.append("No current price available")
        elif current_price < 1.0:
            result.passed = False
            result.reasons.append(f"Penny stock detected (${current_price:.4f}) — blocked")

        # 14. Position size (fractional shares; the dollar cap always wins)
        if result.passed:
            if is_exit:
                result.suggested_quantity = round(held_quantity, 6)
            else:
                multiplier = max(0.0, min(size_multiplier, 1.0))  # can shrink, never exceed the cap
                max_spend = min(s.max_trade_size_usd, account_cash * 0.1) * multiplier
                exposure_room = s.max_ticker_exposure_usd - held_market_value
                max_spend = min(max_spend, exposure_room)
                if max_spend < 1.0:
                    result.passed = False
                    if exposure_room < 1.0:
                        result.reasons.append(
                            f"Max exposure for {signal.ticker} reached: ${held_market_value:.2f} "
                            f"of ${s.max_ticker_exposure_usd:.2f}"
                        )
                    else:
                        result.reasons.append(f"Trade size too small: ${max_spend:.2f} (minimum $1)")
                else:
                    qty = int(max_spend / current_price * 10_000) / 10_000  # round DOWN to 4 dp
                    if qty <= 0:
                        result.passed = False
                        result.reasons.append("Computed quantity is zero")
                    else:
                        result.suggested_quantity = qty
                        result.suggested_stop_loss = round(current_price * (1 - s.stop_loss_pct / 100), 2)
                        result.suggested_take_profit = round(current_price * (1 + s.take_profit_pct / 100), 2)

        if not result.passed and not result.reasons:
            result.reasons.append("Unknown risk check failure")

        return result

    # ------------------------------------------------------------------
    # Status report
    # ------------------------------------------------------------------

    def get_status(self) -> dict:
        self._maybe_reset_daily_counters()
        s = self._settings
        return {
            "bot_running": self._bot_running and not self._emergency_stopped and not self._manual_paused,
            "paper_mode": s.is_paper_mode,
            "emergency_stopped": self._emergency_stopped,
            "manually_paused": self._manual_paused,
            "daily_loss_usd": round(self._daily_loss_usd, 2),
            "max_daily_loss_usd": s.max_daily_loss_usd,
            "daily_loss_pct": round(
                (self._daily_loss_usd / s.max_daily_loss_usd * 100) if s.max_daily_loss_usd else 0, 1
            ),
            "trades_today": self._trades_today,
            "max_trades_per_day": s.max_trades_per_day,
            "realized_pnl_today": round(self._daily_realized_pnl, 2),
            "max_daily_loss_remaining": round(
                max(0, s.max_daily_loss_usd - self._daily_loss_usd), 2
            ),
        }

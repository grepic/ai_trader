"""Tests for the Risk Management Engine."""

import pytest
from unittest.mock import AsyncMock, MagicMock
from datetime import datetime, timezone

from app.services.risk.engine import MarketConditions, RiskEngine
from app.schemas.core import AISignalOut


def make_signal(
    ticker="AAPL",
    confidence=85.0,
    trade_decision="BUY",
    risk_level="medium",
) -> AISignalOut:
    return AISignalOut(
        id="sig-001",
        ticker=ticker,
        event_summary="Test signal",
        event_type="earnings",
        sentiment="positive",
        confidence=confidence,
        expected_time_horizon="hours",
        expected_price_impact="medium",
        risk_level=risk_level,
        trade_decision=trade_decision,
        reasoning_summary="Test reasoning",
        sources_used=["test_source"],
        model_used="test-model",
        created_at=datetime.now(timezone.utc),
    )


# Market data that confirms a BUY (price up, normal+ volume, tight spread)
GOOD_MARKET = MarketConditions(spread_pct=0.05, day_change_pct=1.2, relative_volume=1.5, source="test")


@pytest.fixture
def risk():
    return RiskEngine()


class TestEmergencyStop:
    def test_emergency_stop_blocks_all_trades(self, risk):
        risk.emergency_stop()
        status = risk.get_status()
        assert status["emergency_stopped"] is True
        assert status["bot_running"] is False

    @pytest.mark.asyncio
    async def test_emergency_stop_fails_risk_check(self, risk):
        risk.emergency_stop()
        signal = make_signal()
        result = await risk.check_trade(
            signal=signal,
            current_price=150.0,
            account_cash=10000.0,
            open_position_count=0,
            market_open=True,
            market=GOOD_MARKET,
        )
        assert result.passed is False
        assert "Emergency stop" in result.notes

    def test_cannot_resume_after_emergency_stop(self, risk):
        risk.emergency_stop()
        risk.resume()
        assert risk.get_status()["emergency_stopped"] is True


class TestManualPause:
    @pytest.mark.asyncio
    async def test_paused_bot_blocks_trades(self, risk):
        risk.pause()
        signal = make_signal()
        result = await risk.check_trade(
            signal=signal,
            current_price=150.0,
            account_cash=10000.0,
            open_position_count=0,
            market_open=True,
            market=GOOD_MARKET,
        )
        assert result.passed is False
        assert "paused" in result.notes.lower()

    @pytest.mark.asyncio
    async def test_resumed_bot_allows_trades(self, risk):
        risk.pause()
        risk.resume()
        signal = make_signal()
        # Use price within max_trade_size_usd ($25 default) so trade size check passes
        result = await risk.check_trade(
            signal=signal,
            current_price=10.0,
            account_cash=10000.0,
            open_position_count=0,
            market_open=True,
            market=GOOD_MARKET,
        )
        assert result.passed is True


class TestDailyLossLimit:
    @pytest.mark.asyncio
    async def test_daily_loss_limit_blocks_trade(self, risk):
        # Simulate losing $60 (over the $50 default limit)
        risk.record_trade_result("AAPL", -60.0)
        signal = make_signal()
        result = await risk.check_trade(
            signal=signal,
            current_price=150.0,
            account_cash=10000.0,
            open_position_count=0,
            market_open=True,
            market=GOOD_MARKET,
        )
        assert result.passed is False
        assert "Daily loss limit" in result.notes

    @pytest.mark.asyncio
    async def test_within_daily_loss_limit_passes(self, risk):
        # Simulate losing $20 (under $50 limit)
        risk.record_trade_result("AAPL", -20.0)
        signal = make_signal()
        result = await risk.check_trade(
            signal=signal,
            current_price=10.0,  # price within $25 max trade size
            account_cash=10000.0,
            open_position_count=0,
            market_open=True,
            market=GOOD_MARKET,
        )
        assert result.passed is True


class TestConfidenceThreshold:
    @pytest.mark.asyncio
    async def test_low_confidence_blocks_trade(self, risk):
        signal = make_signal(confidence=50.0)  # Below 80 default threshold
        result = await risk.check_trade(
            signal=signal,
            current_price=150.0,
            account_cash=10000.0,
            open_position_count=0,
            market_open=True,
            market=GOOD_MARKET,
        )
        assert result.passed is False
        assert "confidence" in result.notes.lower()

    @pytest.mark.asyncio
    async def test_high_confidence_passes(self, risk):
        signal = make_signal(confidence=90.0)
        result = await risk.check_trade(
            signal=signal,
            current_price=10.0,  # price within $25 max trade size
            account_cash=10000.0,
            open_position_count=0,
            market_open=True,
            market=GOOD_MARKET,
        )
        assert result.passed is True


class TestMaxTradeSizeCalculation:
    @pytest.mark.asyncio
    async def test_trade_size_calculated_correctly(self, risk):
        signal = make_signal(confidence=90.0)
        result = await risk.check_trade(
            signal=signal,
            current_price=10.0,
            account_cash=1000.0,
            open_position_count=0,
            market_open=True,
            market=GOOD_MARKET,
        )
        assert result.passed is True
        assert result.suggested_quantity is not None
        # Max trade is min($25, 10% of $1000=$100) = $25 → 2.5 shares at $10
        expected_max = min(25.0, 1000.0 * 0.1)
        expected_qty = expected_max / 10.0
        assert abs(result.suggested_quantity - expected_qty) < 0.01

    @pytest.mark.asyncio
    async def test_penny_stock_blocked(self, risk):
        signal = make_signal(confidence=90.0)
        result = await risk.check_trade(
            signal=signal,
            current_price=0.50,  # Penny stock
            account_cash=10000.0,
            open_position_count=0,
            market_open=True,
            market=GOOD_MARKET,
        )
        assert result.passed is False

    @pytest.mark.asyncio
    async def test_expensive_stock_with_low_cash_blocked(self, risk):
        signal = make_signal(confidence=90.0)
        result = await risk.check_trade(
            signal=signal,
            current_price=500.0,  # Expensive stock
            account_cash=5.0,     # Almost no cash: 10% = $0.50 < $1 minimum
            open_position_count=0,
            market_open=True,
            market=GOOD_MARKET,
        )
        assert result.passed is False


class TestMaxPositions:
    @pytest.mark.asyncio
    async def test_max_positions_blocks_new_buy(self, risk):
        signal = make_signal(trade_decision="BUY")
        result = await risk.check_trade(
            signal=signal,
            current_price=50.0,
            account_cash=10000.0,
            open_position_count=5,  # At max (default 5)
            market_open=True,
            market=GOOD_MARKET,
        )
        assert result.passed is False
        assert "Max open positions" in result.notes


class TestMarketClosed:
    @pytest.mark.asyncio
    async def test_market_closed_blocks_trade(self, risk):
        signal = make_signal()
        result = await risk.check_trade(
            signal=signal,
            current_price=150.0,
            account_cash=10000.0,
            open_position_count=0,
            market_open=False,  # Market closed
        )
        assert result.passed is False
        assert "Market is closed" in result.notes


class TestExtremeRisk:
    @pytest.mark.asyncio
    async def test_extreme_risk_blocks_trade(self, risk):
        signal = make_signal(risk_level="extreme")
        result = await risk.check_trade(
            signal=signal,
            current_price=150.0,
            account_cash=10000.0,
            open_position_count=0,
            market_open=True,
            market=GOOD_MARKET,
        )
        assert result.passed is False
        assert "EXTREME" in result.notes


class TestCooldown:
    @pytest.mark.asyncio
    async def test_cooldown_blocks_rapid_trades(self, risk):
        risk.set_cooldown("AAPL", seconds=3600)  # 1 hour cooldown
        signal = make_signal(ticker="AAPL")
        result = await risk.check_trade(
            signal=signal,
            current_price=150.0,
            account_cash=10000.0,
            open_position_count=0,
            market_open=True,
            market=GOOD_MARKET,
        )
        assert result.passed is False
        assert "cooldown" in result.notes.lower()


class TestPositionSizing:
    """The $25 limit must work for expensive stocks via fractional shares."""

    @pytest.mark.asyncio
    async def test_expensive_stock_gets_fractional_quantity(self, risk):
        result = await risk.check_trade(
            signal=make_signal(confidence=90.0),
            current_price=480.0,
            account_cash=100_000.0,
            open_position_count=0,
            market_open=True,
            market=GOOD_MARKET,
        )
        assert result.passed is True
        assert result.suggested_quantity * 480.0 <= 25.0 + 1e-9
        assert result.suggested_quantity > 0.05

    @pytest.mark.asyncio
    async def test_size_multiplier_never_exceeds_cap(self, risk):
        result = await risk.check_trade(
            signal=make_signal(confidence=95.0),
            current_price=100.0,
            account_cash=100_000.0,
            open_position_count=0,
            market_open=True,
            market=GOOD_MARKET,
            size_multiplier=1.5,
        )
        assert result.passed is True
        assert result.suggested_quantity * 100.0 <= 25.0 + 1e-9

    @pytest.mark.asyncio
    async def test_size_multiplier_can_shrink(self, risk):
        result = await risk.check_trade(
            signal=make_signal(confidence=95.0),
            current_price=100.0,
            account_cash=100_000.0,
            open_position_count=0,
            market_open=True,
            market=GOOD_MARKET,
            size_multiplier=0.5,
        )
        assert abs(result.suggested_quantity - 0.125) < 1e-9

    @pytest.mark.asyncio
    async def test_ticker_exposure_limit(self, risk):
        result = await risk.check_trade(
            signal=make_signal(confidence=95.0),
            current_price=100.0,
            account_cash=100_000.0,
            open_position_count=1,
            market_open=True,
            market=GOOD_MARKET,
            held_quantity=0.5,
            held_market_value=50.0,
        )
        assert result.passed is False
        assert any("exposure" in r.lower() for r in result.reasons)


class TestSellRules:
    @pytest.mark.asyncio
    async def test_sell_without_position_is_blocked(self, risk):
        result = await risk.check_trade(
            signal=make_signal(confidence=95.0, trade_decision="SELL"),
            current_price=100.0,
            account_cash=100_000.0,
            open_position_count=0,
            market_open=True,
            market=GOOD_MARKET,
        )
        assert result.passed is False
        assert any("short" in r.lower() for r in result.reasons)

    @pytest.mark.asyncio
    async def test_sell_closes_whole_held_position(self, risk):
        result = await risk.check_trade(
            signal=make_signal(confidence=95.0, trade_decision="SELL"),
            current_price=100.0,
            account_cash=100_000.0,
            open_position_count=1,
            market_open=True,
            held_quantity=0.25,
            held_market_value=25.0,
        )
        assert result.passed is True
        assert result.suggested_quantity == 0.25

    @pytest.mark.asyncio
    async def test_sell_allowed_after_daily_loss_limit(self, risk):
        risk.record_trade_result("AAPL", -80.0)
        result = await risk.check_trade(
            signal=make_signal(confidence=95.0, trade_decision="SELL"),
            current_price=100.0,
            account_cash=100_000.0,
            open_position_count=1,
            market_open=True,
            held_quantity=0.25,
            held_market_value=25.0,
        )
        assert result.passed is True


class TestMarketConfirmation:
    @pytest.mark.asyncio
    async def test_buy_blocked_without_market_data(self, risk):
        result = await risk.check_trade(
            signal=make_signal(confidence=95.0),
            current_price=100.0,
            account_cash=100_000.0,
            open_position_count=0,
            market_open=True,
        )
        assert result.passed is False

    @pytest.mark.asyncio
    async def test_buy_blocked_when_price_falling(self, risk):
        market = MarketConditions(spread_pct=0.05, day_change_pct=-0.8, relative_volume=2.0)
        result = await risk.check_trade(
            signal=make_signal(confidence=95.0),
            current_price=100.0,
            account_cash=100_000.0,
            open_position_count=0,
            market_open=True,
            market=market,
        )
        assert result.passed is False
        assert any("Price does not confirm" in r for r in result.reasons)

    @pytest.mark.asyncio
    async def test_wide_spread_blocked(self, risk):
        market = MarketConditions(spread_pct=2.0, day_change_pct=1.0, relative_volume=2.0)
        result = await risk.check_trade(
            signal=make_signal(confidence=95.0),
            current_price=100.0,
            account_cash=100_000.0,
            open_position_count=0,
            market_open=True,
            market=market,
        )
        assert result.passed is False
        assert any("Spread" in r for r in result.reasons)

    @pytest.mark.asyncio
    async def test_extreme_volatility_blocked(self, risk):
        market = MarketConditions(spread_pct=0.05, day_change_pct=12.0, relative_volume=3.0)
        result = await risk.check_trade(
            signal=make_signal(confidence=95.0),
            current_price=100.0,
            account_cash=100_000.0,
            open_position_count=0,
            market_open=True,
            market=market,
        )
        assert result.passed is False
        assert any("volatility" in r.lower() for r in result.reasons)

    @pytest.mark.asyncio
    async def test_abnormal_account_blocked(self, risk):
        result = await risk.check_trade(
            signal=make_signal(confidence=95.0),
            current_price=100.0,
            account_cash=100_000.0,
            open_position_count=0,
            market_open=True,
            market=GOOD_MARKET,
            account_status="ACCOUNT_RESTRICTED",
        )
        assert result.passed is False


class TestControlStatePersistence:
    def test_export_import_roundtrip(self, risk):
        risk.emergency_stop()
        state = risk.export_control_state()
        fresh = RiskEngine()
        fresh.import_control_state(state)
        assert fresh.get_status()["emergency_stopped"] is True
        assert fresh.get_status()["bot_running"] is False

    def test_sync_daily_stats_sets_loss(self, risk):
        risk.sync_daily_stats(-60.0, 4, {"AAPL": 3, "MSFT": 1})
        status = risk.get_status()
        assert status["daily_loss_usd"] == 60.0
        assert status["trades_today"] == 4

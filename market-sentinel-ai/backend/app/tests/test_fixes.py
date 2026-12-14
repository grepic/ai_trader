"""Regression tests for the fixes made while finishing the MVP."""

from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient

from app.database import AsyncSessionLocal, Base, create_tables, engine
from app.models.core import Order
from app.services.broker.mock_broker import MockBrokerClient
from app.services.market_data.market_hours import is_market_open, relative_volume
from app.services.strategy.pnl_tracker import PnLTracker, match_fifo


@pytest.fixture(autouse=True)
async def setup_db():
    await create_tables()
    yield
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


def _order(ticker, side, qty, price, minutes_ago):
    t = datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)
    return Order(
        ticker=ticker, side=side, order_type="market", quantity=qty,
        filled_quantity=qty, filled_price=price, status="filled",
        paper_mode=True, submitted_at=t, filled_at=t,
    )


class TestSharedRiskEngine:
    async def test_api_and_scheduler_use_same_engine(self):
        from app.api.deps import get_risk_engine as api_engine
        from app.jobs.scheduler import _get_risk as scheduler_engine
        assert api_engine() is scheduler_engine()

    async def test_emergency_stop_from_api_blocks_scheduler(self):
        from app.jobs.scheduler import _get_risk
        from app.main import app
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            r = await c.post("/api/bot/emergency-stop")
            assert r.status_code == 200
        assert _get_risk().get_status()["emergency_stopped"] is True

    async def test_emergency_stop_is_persisted(self):
        from app.main import app
        from app.services.risk.engine import RiskEngine
        from app.services.risk.state import load_control_state
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            r = await c.post("/api/bot/emergency-stop")
            assert r.status_code == 200
        fresh = RiskEngine()
        async with AsyncSessionLocal() as db:
            await load_control_state(db, fresh)
        assert fresh.get_status()["emergency_stopped"] is True


class TestFifoPnl:
    def test_fifo_uses_oldest_lot_first(self):
        orders = [
            _order("AAPL", "buy", 1.0, 100.0, 30),
            _order("AAPL", "buy", 1.0, 110.0, 20),
            _order("AAPL", "sell", 1.5, 120.0, 10),
        ]
        closed = match_fifo(orders)
        assert len(closed) == 2
        assert round(sum(t.pnl for t in closed), 2) == round(20.0 + 0.5 * 10.0, 2)

    async def test_daily_stats_count_real_wins_and_losses(self):
        async with AsyncSessionLocal() as db:
            for o in [
                _order("AAPL", "buy", 1.0, 100.0, 50),
                _order("AAPL", "sell", 1.0, 90.0, 40),   # loss -10
                _order("MSFT", "buy", 1.0, 100.0, 30),
                _order("MSFT", "sell", 1.0, 103.0, 20),  # win +3
            ]:
                db.add(o)
            await db.commit()
            tracker = PnLTracker()
            stats = await tracker.get_trade_stats_today(db)
            realized = await tracker.get_daily_realized_pnl(db)
        assert stats["winning_trades"] == 1
        assert stats["losing_trades"] == 1
        assert stats["worst_trade_ticker"] == "AAPL"
        assert realized == -7.0

    async def test_daily_loss_limit_comes_from_orders(self):
        from app.services.risk.engine import RiskEngine
        from app.services.risk.state import sync_daily_stats
        async with AsyncSessionLocal() as db:
            db.add(_order("TSLA", "buy", 1.0, 200.0, 50))
            db.add(_order("TSLA", "sell", 1.0, 140.0, 40))  # -60 > $50 limit
            await db.commit()
            risk = RiskEngine()
            await sync_daily_stats(db, risk)
        assert risk.get_status()["daily_loss_usd"] == 60.0


class TestMockBroker:
    async def test_restore_from_orders(self):
        broker = MockBrokerClient(initial_cash=1000.0)
        broker.restore_from_orders([
            _order("AAPL", "buy", 0.1, 200.0, 30),
            _order("MSFT", "buy", 0.05, 400.0, 20),
            _order("MSFT", "sell", 0.05, 410.0, 10),
        ])
        positions = await broker.get_positions()
        assert [p.ticker for p in positions] == ["AAPL"]
        account = await broker.get_account()
        assert round(account.cash, 2) == round(1000 - 20 - 20 + 20.5, 2)

    async def test_nyse_hours(self):
        # Saturday
        assert is_market_open(datetime(2026, 12, 12, 16, 0, tzinfo=timezone.utc)) is False
        # Monday 15:00 UTC = 10:00 New York
        assert is_market_open(datetime(2026, 12, 14, 15, 0, tzinfo=timezone.utc)) is True
        # Christmas
        assert is_market_open(datetime(2026, 12, 25, 16, 0, tzinfo=timezone.utc)) is False

    def test_relative_volume_midday(self):
        noon_ny = datetime(2026, 12, 14, 17, 15, tzinfo=timezone.utc)  # 12:15 NY, ~42% of session
        rv = relative_volume(5_000_000, 10_000_000, noon_ny)
        assert 1.1 < rv < 1.3

    async def test_limit_order_rests_when_not_marketable(self):
        broker = MockBrokerClient()
        order = await broker.submit_limit_order("AAPL", "buy", 1.0, limit_price=1.0)
        assert order.status == "pending"
        assert await broker.get_positions() == []


class TestYfinanceMultiIndex:
    def test_multiindex_columns(self):
        from datetime import date
        from unittest.mock import patch
        import pandas as pd
        from app.services.market_data.price_feed import _fetch_bars_sync

        idx = pd.date_range("2024-01-02", periods=3, freq="B")
        cols = pd.MultiIndex.from_tuples([("Close", "AAPL"), ("Volume", "AAPL")], names=["Price", "Ticker"])
        df = pd.DataFrame([[100.0, 1e6], [101.0, 2e6], [102.0, 3e6]], index=idx, columns=cols)
        with patch("yfinance.download", return_value=df):
            bars = _fetch_bars_sync("AAPL", date(2024, 1, 2), date(2024, 1, 5))
        assert [b.close for b in bars] == [100.0, 101.0, 102.0]
        assert bars[0].day == date(2024, 1, 2)
        assert bars[2].volume == 3e6


class TestCorroboration:
    def _verify(self, related):
        from app.services.verification.engine import VerificationEngine
        return VerificationEngine().verify(
            source_id="a",
            source_name="Reuters",
            source_type="news",
            ticker="AAPL",
            headline="Apple beats quarterly earnings estimates, revenue up 12%",
            content=None,
            published_at=datetime.now(timezone.utc),
            related=related,
        )

    def test_single_reuters_story_is_alert_only(self):
        assert self._verify([]).recommended_action == "ALERT_ONLY"

    def test_two_independent_credible_sources_allow_trade(self):
        from app.services.verification.engine import RelatedItem
        result = self._verify([
            RelatedItem("b", "Bloomberg", "news", "Apple earnings beat expectations as quarterly revenue jumps"),
        ])
        assert result.corroborating_source_ids == ["b"]
        assert result.recommended_action == "TRADE_ALLOWED"

    def test_reposts_of_same_story_do_not_count(self):
        from app.services.verification.engine import RelatedItem
        same = "Apple beats quarterly earnings estimates, revenue up 12%"
        result = self._verify([
            RelatedItem("b", "Yahoo Finance", "news", same),
            RelatedItem("c", "MarketWatch", "news", same),
        ])
        assert result.corroborating_source_ids == []
        assert result.recommended_action == "ALERT_ONLY"

    def test_same_publisher_twice_is_not_independent(self):
        from app.services.verification.engine import RelatedItem
        result = self._verify([
            RelatedItem("b", "reuters.com", "news", "Apple quarterly earnings beat, strong revenue growth"),
        ])
        assert result.corroborating_source_ids == []

    def test_low_credibility_source_does_not_corroborate(self):
        from app.services.verification.engine import RelatedItem
        result = self._verify([
            RelatedItem("b", "reddit/r/stocks", "social", "AAPL earnings beat, strong revenue growth"),
        ])
        assert result.corroborating_source_ids == []


class TestDemoSources:
    def test_demo_sources_off_by_default(self, monkeypatch):
        from app.config import get_settings
        from app.services.data_ingestion.sources import get_all_sources
        get_settings.cache_clear()
        monkeypatch.delenv("DEMO_MODE", raising=False)
        names = [type(s).__name__ for s in get_all_sources()]
        assert not any(n.startswith("Mock") for n in names)
        get_settings.cache_clear()

    async def test_demo_items_are_labelled(self, monkeypatch):
        from app.config import get_settings
        from app.services.data_ingestion.sources import MockNewsSource, get_all_sources
        monkeypatch.setenv("DEMO_MODE", "true")
        get_settings.cache_clear()
        try:
            assert any(type(s).__name__ == "MockNewsSource" for s in get_all_sources())
            import random
            random.seed(1)
            items = []
            while not items:
                items = await MockNewsSource().fetch(["AAPL"])
            assert "[DEMO]" in items[0]["source_name"]
            assert items[0]["headline"].startswith("[DEMO]")
            assert ".invalid/" in items[0]["source_url"]
        finally:
            get_settings.cache_clear()

"""Dashboard controls: editable risk limits, API token, emergency reset, backtest modes."""

from datetime import date

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import get_settings
from app.database import create_tables, engine
from app.main import app
from app.services.risk import limits as risk_limits


@pytest.fixture(autouse=True)
async def setup_db():
    await create_tables()
    s = get_settings()
    saved = {k: getattr(s, k) for k in risk_limits.EDITABLE}
    saved_token = s.api_token
    risk_limits.reset_limits_snapshot()
    yield
    for k, v in saved.items():
        object.__setattr__(s, k, v)
    object.__setattr__(s, "api_token", saved_token)
    risk_limits.reset_limits_snapshot()
    async with engine.begin() as conn:
        from app.database import Base
        await conn.run_sync(Base.metadata.drop_all)


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


class TestRiskLimits:
    async def test_can_make_stricter(self, client):
        r = await client.put("/api/risk/limits", json={"max_trade_size_usd": 10, "min_confidence_to_trade": 90})
        assert r.status_code == 200, r.text
        assert get_settings().max_trade_size_usd == 10
        assert get_settings().min_confidence_to_trade == 90
        assert r.json()["max_trade_size_usd"]["value"] == 10

    async def test_cannot_loosen_beyond_env(self, client):
        env = get_settings().max_trade_size_usd
        r = await client.put("/api/risk/limits", json={"max_trade_size_usd": env + 1})
        assert r.status_code == 400
        assert get_settings().max_trade_size_usd == env
        r = await client.put("/api/risk/limits", json={"min_confidence_to_trade": 10})
        assert r.status_code == 400

    async def test_unknown_field_rejected(self, client):
        r = await client.put("/api/risk/limits", json={"real_trading_enabled": 1})
        assert r.status_code == 400
        assert get_settings().real_trading_enabled is False

    async def test_persisted_and_reloaded(self, client):
        from app.database import AsyncSessionLocal

        await client.put("/api/risk/limits", json={"max_open_positions": 2})
        object.__setattr__(get_settings(), "max_open_positions", 5)
        async with AsyncSessionLocal() as db:
            await risk_limits.load_limits(db)
        assert get_settings().max_open_positions == 2


class TestApiToken:
    async def test_write_requires_token_when_set(self, client):
        object.__setattr__(get_settings(), "api_token", "secret-test")
        r = await client.post("/api/bot/pause")
        assert r.status_code == 401
        r = await client.post("/api/bot/pause", headers={"Authorization": "Bearer wrong"})
        assert r.status_code == 401
        r = await client.post("/api/bot/pause", headers={"Authorization": "Bearer secret-test"})
        assert r.status_code == 200
        # Reading stays open
        assert (await client.get("/api/risk/status")).status_code == 200

    async def test_no_token_configured_is_open(self, client):
        r = await client.post("/api/bot/pause")
        assert r.status_code == 200


class TestEmergencyReset:
    async def test_reset_leaves_bot_paused(self, client):
        assert (await client.post("/api/bot/emergency-stop")).status_code == 200
        assert (await client.post("/api/bot/resume")).status_code == 400
        r = await client.post("/api/bot/reset-emergency")
        assert r.status_code == 200
        status = (await client.get("/api/risk/status")).json()
        assert status["emergency_stopped"] is False
        assert status["bot_running"] is False
        assert (await client.post("/api/bot/resume")).status_code == 200


class TestBacktestModes:
    def test_proxy_mode_is_deterministic_and_reported(self):
        from app.services.backtesting.engine import BacktestEngine

        a = BacktestEngine().run(["AAPL", "NVDA"], "2025-01-01", "2025-06-30")
        b = BacktestEngine().run(["AAPL", "NVDA"], "2025-01-01", "2025-06-30")
        assert a == b
        assert a["signal_mode"] == "price_volume_proxy"
        assert a["data_source"] == "synthetic"
        # Only weekdays in the equity curve
        assert all(date.fromisoformat(p["date"]).weekday() < 5 for p in a["equity_curve"])
        # Position size never above the cap
        assert all(t["quantity"] * t["entry_price"] <= get_settings().max_trade_size_usd + 0.01 for t in a["trades"])

    def test_stored_signals_mode(self):
        from app.services.backtesting.engine import BacktestEngine, HistoricalSignal

        sig = [HistoricalSignal(date(2025, 2, 3), "AAPL", "BUY", 95.0)]
        r = BacktestEngine().run(["AAPL"], "2025-01-01", "2025-04-30", signals=sig)
        assert r["signal_mode"] == "stored_signals"
        assert r["total_trades"] == 1
        assert r["trades"][0]["entry_date"] == "2025-02-03"
        assert r["trades"][0]["exit_reason"] in ("stop_loss", "take_profit", "time_stop")

    def test_low_confidence_signal_ignored(self):
        from app.services.backtesting.engine import BacktestEngine, HistoricalSignal

        sig = [HistoricalSignal(date(2025, 2, 3), "AAPL", "BUY", 40.0)]
        r = BacktestEngine().run(["AAPL"], "2025-01-01", "2025-04-30", signals=sig)
        assert r["total_trades"] == 0
        assert r["final_capital"] == r["initial_capital"]

    async def test_api_rejects_unknown_strategy(self, client):
        r = await client.post("/api/backtest/run", json={
            "tickers": ["AAPL"], "start_date": "2025-01-01", "end_date": "2025-03-01", "strategy": "nope"})
        assert r.status_code == 400

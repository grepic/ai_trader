"""pytest configuration — async fixtures and test settings."""

import os

# Use in-memory SQLite for tests (no PostgreSQL required)
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"
os.environ["PAPER_TRADING_ONLY"] = "true"
os.environ["REAL_TRADING_ENABLED"] = "false"
os.environ["OPENAI_API_KEY"] = "test-key-not-real"
os.environ["ALPACA_API_KEY"] = ""
os.environ["ALPACA_SECRET_KEY"] = ""

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _no_network_market_data(monkeypatch):
    """
    Tests must never hit Yahoo Finance. Any yfinance call that a test does not
    patch itself raises, so code falls back to its offline path (synthetic
    prices / mock prices). Tests that patch yfinance explicitly still win,
    because their patch is applied on top of this one.
    """
    import yfinance

    def _blocked(*_a, **_kw):
        raise RuntimeError("network access to yfinance is disabled in tests")

    monkeypatch.setattr(yfinance, "download", _blocked)
    monkeypatch.setattr(yfinance, "Ticker", _blocked)
    from app.services.market_data import price_feed
    price_feed.invalidate_cache()
    yield


@pytest.fixture(autouse=True)
def _fresh_shared_risk_engine():
    """Each test starts with a clean shared RiskEngine (no leftover emergency stop)."""
    from app.api.rate_limit import bot_control_limiter
    from app.services.risk.state import reset_risk_engine
    reset_risk_engine()
    bot_control_limiter.reset()
    yield
    reset_risk_engine()

"""Factory for creating the appropriate broker client."""

from __future__ import annotations

from functools import lru_cache

from app.config import get_settings
from app.services.broker.alpaca_broker import AlpacaBrokerClient
from app.services.broker.base import BrokerClient
from app.services.broker.mock_broker import MockBrokerClient


@lru_cache(maxsize=1)
def get_broker_client() -> BrokerClient:
    settings = get_settings()
    if settings.has_alpaca:
        is_paper_url = "paper-api" in settings.alpaca_base_url
        if not is_paper_url and settings.is_paper_mode:
            # Safety: a live Alpaca URL is only allowed after the explicit
            # double opt-in (PAPER_TRADING_ONLY=false + REAL_TRADING_ENABLED=true).
            raise RuntimeError(
                "ALPACA_BASE_URL points to a LIVE account but paper trading mode is on. "
                "Use https://paper-api.alpaca.markets or explicitly enable real trading."
            )
        return AlpacaBrokerClient(
            api_key=settings.alpaca_api_key,
            secret_key=settings.alpaca_secret_key,
            base_url=settings.alpaca_base_url,
        )
    # Fall back to mock broker with live yfinance prices when Alpaca is not configured.
    # It follows real NYSE hours unless MOCK_MARKET_ALWAYS_OPEN=true (demo).
    return MockBrokerClient(
        use_live_prices=True,
        market_hours="always" if settings.mock_market_always_open else "nyse",
    )

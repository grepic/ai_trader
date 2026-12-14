"""Application configuration loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- App ---
    app_env: Literal["development", "staging", "production"] = "development"
    secret_key: str = "insecure-dev-secret-change-in-production"
    log_level: str = "INFO"
    cors_origins: str = "http://localhost:3000,http://localhost:5173"

    # --- Database ---
    database_url: str = "postgresql+asyncpg://sentinel:sentinel@localhost:5432/market_sentinel"

    # --- Redis ---
    redis_url: str = "redis://localhost:6379/0"

    # --- AI ---
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"

    # --- Alpaca ---
    alpaca_api_key: str = ""
    alpaca_secret_key: str = ""
    alpaca_base_url: str = "https://paper-api.alpaca.markets"

    # --- Safety (explicit opt-in required for live trading) ---
    paper_trading_only: bool = True
    real_trading_enabled: bool = False

    # --- Risk Limits ---
    max_daily_loss_usd: float = 50.0
    max_trade_size_usd: float = 25.0
    max_open_positions: int = 5
    min_confidence_to_trade: float = 80.0
    min_confidence_for_alert: float = 50.0
    allow_shorting: bool = False
    allow_options: bool = False
    max_trades_per_day: int = 20
    max_trades_per_ticker_per_day: int = 3
    max_ticker_exposure_usd: float = 50.0
    max_spread_pct: float = 0.5  # block if bid/ask spread is wider than this (% of price)
    extreme_volatility_pct: float = 8.0  # block new entries if |day move| exceeds this
    allow_extreme_volatility: bool = False
    require_price_volume_confirmation: bool = True
    min_relative_volume: float = 1.0  # today's volume vs normal pace for this time of day
    stop_loss_pct: float = 3.0
    take_profit_pct: float = 5.0
    trade_cooldown_seconds: int = 300

    # --- Data / demo mode ---
    # Demo sources generate FAKE headlines for testing the pipeline. They are
    # only used when DEMO_MODE=true and every item is clearly labelled [DEMO].
    demo_mode: bool = False
    # Mock broker: pretend the market is always open (demo only). Default uses real NYSE hours.
    mock_market_always_open: bool = False

    # --- API security ---
    # When set, all POST/DELETE/PUT endpoints require header "Authorization: Bearer <token>".
    api_token: str = ""

    # --- Telegram ---
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""

    # --- Email ---
    email_smtp_host: str = "smtp.gmail.com"
    email_smtp_port: int = 587
    email_username: str = ""
    email_password: str = ""
    email_from: str = ""
    email_to: str = ""

    # --- News APIs ---
    newsapi_key: str = ""
    alphavantage_key: str = ""

    # --- SEC EDGAR (free; SEC requires "Name email" in the User-Agent) ---
    sec_user_agent: str = ""

    # --- Social APIs ---
    twitter_bearer_token: str = ""
    reddit_client_id: str = ""
    reddit_client_secret: str = ""

    @model_validator(mode="after")
    def enforce_paper_trading_safety(self) -> "Settings":
        """Real trading requires explicit double opt-in (works for env vars and .env file)."""
        if self.paper_trading_only and self.real_trading_enabled:
            raise ValueError(
                "Cannot enable REAL_TRADING_ENABLED when PAPER_TRADING_ONLY=true. "
                "Set PAPER_TRADING_ONLY=false first (understand the risks)."
            )
        return self

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_paper_mode(self) -> bool:
        return self.paper_trading_only or not self.real_trading_enabled

    @property
    def has_alpaca(self) -> bool:
        return bool(self.alpaca_api_key and self.alpaca_secret_key)

    @property
    def has_openai(self) -> bool:
        return bool(self.openai_api_key)

    @property
    def has_telegram(self) -> bool:
        return bool(self.telegram_bot_token and self.telegram_chat_id)

    @property
    def has_email(self) -> bool:
        return bool(self.email_username and self.email_password and self.email_to)


@lru_cache
def get_settings() -> Settings:
    return Settings()

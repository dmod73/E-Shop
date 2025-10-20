from __future__ import annotations

import json

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # DB
    DATABASE_URL: str = Field(..., env="DATABASE_URL")

    # Broker & Data
    ALPACA_API_KEY: str = Field(..., env="ALPACA_API_KEY")
    ALPACA_API_SECRET: str = Field(..., env="ALPACA_API_SECRET")
    ALPACA_BASE_URL: str = Field("https://paper-api.alpaca.markets", env="ALPACA_BASE_URL")
    FINNHUB_API_KEY: str = Field(..., env="FINNHUB_API_KEY")

    # App
    SYMBOLS: str = Field("AAPL,MSFT,SPY,QQQ", env="SYMBOLS")
    APP_ENV: str = Field("local", env="APP_ENV")
    LOG_LEVEL: str = Field("INFO", env="LOG_LEVEL")

    model_config = SettingsConfigDict(env_file=".env", case_sensitive=False, extra="ignore")


settings = Settings()


class _AutoSettings(BaseSettings):
    AUTO_NIGHTLY: bool = Field(default=True)
    AUTO_PROMOTE: bool = Field(default=False)
    AUTO_CANARY_PCT: float = Field(default=0.2)

    PROMOTION_POLICY: dict = Field(default_factory=dict)

    model_config = SettingsConfigDict(env_file=".env", case_sensitive=False, extra="ignore")


_AUTO = _AutoSettings()
if isinstance(_AUTO.PROMOTION_POLICY, str):
    try:
        _AUTO.PROMOTION_POLICY = json.loads(_AUTO.PROMOTION_POLICY)
    except Exception:  # pragma: no cover - fallback parsing
        _AUTO.PROMOTION_POLICY = {}

AUTO = _AUTO


class _RunWindowSettings(BaseSettings):
    TRADING_WINDOW: str = Field(default="REGULAR")
    OFFHOURS_QUOTES_PERIOD_SEC: int = Field(default=600)
    OFFHOURS_CANDLES_PERIOD_SEC: int = Field(default=600)

    EXEC_DRY_RUN: bool = Field(default=True)
    ALLOW_BUY: bool = Field(default=True)
    ALLOW_SELL: bool = Field(default=True)

    AUTO_NIGHTLY: bool = Field(default=True)
    AUTO_PROMOTE: bool = Field(default=False)
    AUTO_CANARY_PCT: float = Field(default=0.2)

    model_config = SettingsConfigDict(env_file=".env", case_sensitive=False, extra="ignore")


RUNWIN = _RunWindowSettings()

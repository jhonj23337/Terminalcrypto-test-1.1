"""
TerminalCrypto · backend/core/config.py
Configuración central cargada desde .env
"""

from __future__ import annotations
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # Base de datos
    database_url: str = "postgresql+asyncpg://postgres:password@localhost:5432/terminalcrypto"

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # Binance
    binance_api_key:    str = ""
    binance_api_secret: str = ""

    # CoinMarketCap
    coinmarketcap_api_key: str = ""

    # FRED (Liquidity Monitor)
    fred_api_key: str = ""

    # Telegram
    telegram_bot_token: str = ""
    telegram_chat_id:   str = ""

    # Discord
    discord_webhook_url: str = ""

    # Entorno
    environment: str = "development"
    log_level:   str = "INFO"

    # Scheduler (segundos)
    scan_interval_top200:   int = 14400
    scan_interval_emerging: int = 28800

    # Reglas de alertas
    alert_min_conviction:  float = 60.0
    alert_hierarchies:     str   = "A+,A"
    alert_min_timeframes:  int   = 2
    alert_max_per_scan:    int   = 5
    alert_cooldown_hours:  int   = 6

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def binance_configured(self) -> bool:
        return bool(self.binance_api_key and self.binance_api_secret)

    @property
    def cmc_configured(self) -> bool:
        return bool(self.coinmarketcap_api_key)

    @property
    def telegram_configured(self) -> bool:
        return bool(self.telegram_bot_token and self.telegram_chat_id)

    @property
    def discord_configured(self) -> bool:
        return bool(self.discord_webhook_url)

    @property
    def alert_hierarchy_list(self) -> list[str]:
        return [h.strip() for h in self.alert_hierarchies.split(",")]


@lru_cache
def get_settings() -> Settings:
    return Settings()

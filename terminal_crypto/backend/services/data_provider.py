"""
TerminalCrypto · backend/services/data_provider.py
Fuente de datos OHLCV usando CCXT + Binance.
"""

from __future__ import annotations

import logging
import time
from typing import Optional

import ccxt
import pandas as pd

from analysis_engine.vmc_core_engine.models import Timeframe

logger = logging.getLogger(__name__)

MIN_CANDLES: int = 150
TIMEFRAME_MAP: dict[Timeframe, str] = {
    Timeframe.DAILY:   "1d",
    Timeframe.WEEKLY:  "1w",
    Timeframe.MONTHLY: "1M",
}
CANDLES_TO_FETCH: int = 300


class BinanceDataProvider:
    """Proveedor de datos OHLCV usando Binance a través de CCXT."""

    def __init__(self, api_key: str = "", api_secret: str = "") -> None:
        self._exchange = ccxt.binance({
            "apiKey":          api_key,
            "secret":          api_secret,
            "enableRateLimit": True,
            "options":         {"defaultType": "spot"},
        })
        self._cache: dict[str, tuple[float, pd.DataFrame]] = {}
        self._cache_ttl: int = 300

    def get_ohlcv(
        self,
        symbol:    str,
        timeframe: Timeframe,
        limit:     int = CANDLES_TO_FETCH,
    ) -> Optional[pd.DataFrame]:
        cache_key = f"{symbol}_{timeframe.value}"
        cached    = self._get_from_cache(cache_key)
        if cached is not None:
            return cached

        pair    = self._normalize_symbol(symbol)
        tf_ccxt = TIMEFRAME_MAP[timeframe]
        limit   = max(limit, MIN_CANDLES)

        for attempt in range(3):
            try:
                raw = self._exchange.fetch_ohlcv(pair, tf_ccxt, limit=limit)
                df  = self._to_dataframe(raw)
                if len(df) < MIN_CANDLES:
                    return None
                self._set_cache(cache_key, df)
                return df

            except ccxt.BadSymbol:
                return None
            except (ccxt.NetworkError, ccxt.RequestTimeout) as exc:
                logger.warning("Intento %d fallido %s: %s", attempt + 1, symbol, exc)
                if attempt < 2:
                    time.sleep(2 ** attempt)
            except ccxt.RateLimitExceeded:
                time.sleep(60)
            except Exception as exc:
                logger.error("Error inesperado %s: %s", symbol, exc)
                return None

        return None

    def get_ohlcv_all_timeframes(
        self, symbol: str
    ) -> dict[Timeframe, Optional[pd.DataFrame]]:
        return {
            tf: self.get_ohlcv(symbol, tf)
            for tf in [Timeframe.DAILY, Timeframe.WEEKLY, Timeframe.MONTHLY]
        }

    @staticmethod
    def _normalize_symbol(symbol: str) -> str:
        symbol = symbol.upper().strip()
        return symbol if "/" in symbol else f"{symbol}/USDT"

    @staticmethod
    def _to_dataframe(raw: list) -> pd.DataFrame:
        df = pd.DataFrame(raw, columns=["timestamp","open","high","low","close","volume"])
        df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)
        df.set_index("timestamp", inplace=True)
        df = df.astype(float).dropna()
        df = df[df["volume"] > 0]
        df.sort_index(inplace=True)
        return df

    def _get_from_cache(self, key: str) -> Optional[pd.DataFrame]:
        if key not in self._cache:
            return None
        ts, df = self._cache[key]
        if time.time() - ts > self._cache_ttl:
            del self._cache[key]
            return None
        return df

    def _set_cache(self, key: str, df: pd.DataFrame) -> None:
        self._cache[key] = (time.time(), df)

    def clear_cache(self) -> None:
        self._cache.clear()

"""
TerminalCrypto · context_modules/smart_money_tracker/tracker.py

Detecta señales de movimiento de capital institucional (Smart Money)
usando datos públicos de on-chain y futuros disponibles vía CCXT.

Métricas monitoreadas:
  - Open Interest (cambio porcentual)
  - Funding Rate (presión long/short)
  - Volume Profile (volumen inusual)
  - Liquidaciones acumuladas
  - Ratio Long/Short (si disponible)
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional

import pandas as pd
import ccxt

logger = logging.getLogger(__name__)


@dataclass
class SmartMoneySignal:
    """Resultado del análisis de Smart Money para un activo."""
    symbol:              str
    open_interest_usd:   Optional[float] = None
    oi_change_pct_24h:   Optional[float] = None   # cambio OI en 24h
    funding_rate:        Optional[float] = None   # tasa actual
    funding_sentiment:   str             = "neutral"  # bullish/bearish/neutral
    volume_anomaly:      bool            = False   # volumen inusualmente alto
    volume_change_pct:   Optional[float] = None
    long_short_ratio:    Optional[float] = None   # ratio longs vs shorts
    smart_money_score:   float           = 0.0    # 0-10 score agregado
    signal_direction:    str             = "neutral"  # bullish/bearish/neutral
    notes:               list[str]       = None

    def __post_init__(self):
        if self.notes is None:
            self.notes = []


class SmartMoneyTracker:
    """
    Obtiene y procesa métricas de Smart Money desde Binance Futures.

    Usa el mercado de futuros (USDT-M) que tiene mayor liquidez
    y provee datos de OI y Funding Rate en tiempo real.
    """

    def __init__(self, api_key: str = "", api_secret: str = "") -> None:
        self._exchange = ccxt.binance({
            "apiKey":          api_key,
            "secret":          api_secret,
            "enableRateLimit": True,
            "options":         {"defaultType": "future"},  # futuros USDT-M
        })

    def analyze(self, symbol: str) -> SmartMoneySignal:
        """
        Análisis completo de Smart Money para un activo.

        Args:
            symbol: Ticker base (ej: "BTC", "ETH", "SOL")

        Returns:
            SmartMoneySignal con todas las métricas disponibles.
        """
        pair   = self._to_futures_pair(symbol)
        result = SmartMoneySignal(symbol=symbol)

        result = self._fetch_open_interest(result, pair)
        result = self._fetch_funding_rate(result, pair)
        result = self._fetch_volume_data(result, pair)
        result = self._calculate_score(result)

        return result

    def analyze_batch(self, symbols: list[str]) -> dict[str, SmartMoneySignal]:
        """Analiza múltiples activos."""
        return {s: self.analyze(s) for s in symbols}

    # ── Métricas individuales ────────────────────

    def _fetch_open_interest(
        self, result: SmartMoneySignal, pair: str
    ) -> SmartMoneySignal:
        """Obtiene OI actual desde Binance Futures."""
        try:
            oi_data = self._exchange.fetch_open_interest(pair)
            if oi_data:
                result.open_interest_usd = float(
                    oi_data.get("openInterestValue") or
                    oi_data.get("openInterest", 0)
                )
        except Exception as exc:
            logger.debug("OI no disponible para %s: %s", pair, exc)
        return result

    def _fetch_funding_rate(
        self, result: SmartMoneySignal, pair: str
    ) -> SmartMoneySignal:
        """Obtiene el funding rate actual."""
        try:
            fr_data = self._exchange.fetch_funding_rate(pair)
            if fr_data:
                result.funding_rate = float(fr_data.get("fundingRate", 0) or 0)
                result.funding_sentiment = self._classify_funding(result.funding_rate)
                if result.funding_rate != 0:
                    result.notes.append(
                        f"Funding: {result.funding_rate:.4%} ({result.funding_sentiment})"
                    )
        except Exception as exc:
            logger.debug("Funding rate no disponible para %s: %s", pair, exc)
        return result

    def _fetch_volume_data(
        self, result: SmartMoneySignal, pair: str
    ) -> SmartMoneySignal:
        """Detecta anomalías de volumen comparando últimas 2 velas."""
        try:
            # Obtener últimas 48 velas de 1h para comparar
            ohlcv = self._exchange.fetch_ohlcv(pair, "1h", limit=48)
            if ohlcv and len(ohlcv) >= 24:
                df = pd.DataFrame(
                    ohlcv, columns=["ts","open","high","low","close","volume"]
                )
                vol_24h      = df["volume"].iloc[-24:].sum()
                vol_prev_24h = df["volume"].iloc[-48:-24].sum()

                if vol_prev_24h > 0:
                    change_pct = ((vol_24h - vol_prev_24h) / vol_prev_24h) * 100
                    result.volume_change_pct = round(change_pct, 2)
                    result.volume_anomaly    = change_pct >= 50.0

                    if result.volume_anomaly:
                        result.notes.append(
                            f"Volumen inusual: +{change_pct:.1f}% vs 24h anterior"
                        )
        except Exception as exc:
            logger.debug("Volumen no disponible para %s: %s", pair, exc)
        return result

    # ── Score agregado ───────────────────────────

    def _calculate_score(self, result: SmartMoneySignal) -> SmartMoneySignal:
        """
        Calcula el Smart Money Score (0–10) y determina la dirección.
        
        Componentes:
          Funding Rate     → 0-4 pts
          Volume Anomaly   → 0-3 pts
          Open Interest    → 0-3 pts
        """
        score     = 0.0
        bullish_p = 0
        bearish_p = 0

        # Funding Rate
        if result.funding_rate is not None:
            fr = result.funding_rate
            if fr < -0.01:        # muy negativo: squeeze bajista inminente
                score     += 4.0
                bullish_p += 2
                result.notes.append("Funding extremadamente negativo: squeeze posible")
            elif fr < 0:
                score     += 2.0
                bullish_p += 1
            elif fr > 0.01:       # muy positivo: sobreextendido long
                score     += 2.0
                bearish_p += 2
            elif fr > 0:
                score     += 1.0
                bearish_p += 1

        # Volume anomaly
        if result.volume_anomaly:
            score += 3.0
            if result.funding_sentiment == "bullish":
                bullish_p += 2
            elif result.funding_sentiment == "bearish":
                bearish_p += 2
        elif result.volume_change_pct and result.volume_change_pct > 20:
            score += 1.5

        # Open Interest alto
        if result.open_interest_usd:
            if result.open_interest_usd > 1_000_000_000:    # > 1B
                score += 3.0
            elif result.open_interest_usd > 100_000_000:    # > 100M
                score += 2.0
            elif result.open_interest_usd > 10_000_000:     # > 10M
                score += 1.0

        result.smart_money_score = round(min(score, 10.0), 2)

        # Dirección
        if bullish_p > bearish_p:
            result.signal_direction = "bullish"
        elif bearish_p > bullish_p:
            result.signal_direction = "bearish"
        else:
            result.signal_direction = "neutral"

        return result

    # ── Utilidades ───────────────────────────────

    @staticmethod
    def _to_futures_pair(symbol: str) -> str:
        symbol = symbol.upper().strip()
        return symbol if "/" in symbol else f"{symbol}/USDT:USDT"

    @staticmethod
    def _classify_funding(rate: float) -> str:
        if rate < -0.005:
            return "bullish"   # mercado bajista pagando a longs
        if rate > 0.005:
            return "bearish"   # mercado alcista sobreextendido
        return "neutral"

"""
TerminalCrypto · VMC Core Engine · divergence_detector.py

Detecta las 4 divergencias del VMC Cipher B:
  - Bullish Divergence        → precio hace mínimo más bajo, oscilador no
  - Bearish Divergence        → precio hace máximo más alto, oscilador no
  - Hidden Bullish Divergence → precio hace mínimo más alto, oscilador más bajo
  - Hidden Bearish Divergence → precio hace máximo más bajo, oscilador más alto
"""

from __future__ import annotations

from typing import Optional

import pandas as pd
import numpy as np

from .models import DivergenceResult, DivergenceType, Timeframe


# Ventana de búsqueda de pivotes (velas hacia atrás)
LOOKBACK_PERIOD: int = 14
# Pivote: cuántas velas a cada lado deben ser menores/mayores
PIVOT_BARS:      int = 3


class VMCDivergenceDetector:
    """
    Detecta divergencias comparando pivotes de precio vs oscilador (wt2).
    Se evalúa sobre la ventana más reciente del DataFrame.
    """

    def detect(
        self,
        df: pd.DataFrame,
        symbol: str,
        timeframe: Timeframe,
    ) -> Optional[DivergenceResult]:
        """
        Analiza el DataFrame calculado y devuelve la divergencia más reciente
        si existe, o None si no hay divergencia válida.
        """
        if len(df) < LOOKBACK_PERIOD + PIVOT_BARS * 2:
            return None

        window = df.iloc[-(LOOKBACK_PERIOD + PIVOT_BARS * 2):]

        # Buscar divergencias en orden de prioridad
        result = (
            self._detect_bullish(window, symbol, timeframe)
            or self._detect_bearish(window, symbol, timeframe)
            or self._detect_hidden_bullish(window, symbol, timeframe)
            or self._detect_hidden_bearish(window, symbol, timeframe)
        )

        return result

    # ── Bullish Divergence ───────────────────────
    # Precio: lower low / Oscilador: higher low → señal alcista

    def _detect_bullish(
        self,
        df: pd.DataFrame,
        symbol: str,
        timeframe: Timeframe,
    ) -> Optional[DivergenceResult]:
        price_lows = self._find_lows(df["low"])
        osc_lows   = self._find_lows(df["wt2"])

        if len(price_lows) < 2 or len(osc_lows) < 2:
            return None

        p1, p2 = price_lows[-2], price_lows[-1]
        o1, o2 = osc_lows[-2],   osc_lows[-1]

        # Precio hace mínimo más bajo PERO oscilador hace mínimo más alto
        if p2 < p1 and o2 > o1:
            return DivergenceResult(
                symbol         = symbol,
                timeframe      = timeframe,
                divergence_type= DivergenceType.BULLISH,
                price_high     = max(df["high"].iloc[-1], df["high"].iloc[-2]),
                price_low      = p2,
                osc_high       = max(df["wt2"].iloc[-1], df["wt2"].iloc[-2]),
                osc_low        = o2,
                confirmed      = self._is_confirmed_bullish(df),
            )
        return None

    # ── Bearish Divergence ───────────────────────
    # Precio: higher high / Oscilador: lower high → señal bajista

    def _detect_bearish(
        self,
        df: pd.DataFrame,
        symbol: str,
        timeframe: Timeframe,
    ) -> Optional[DivergenceResult]:
        price_highs = self._find_highs(df["high"])
        osc_highs   = self._find_highs(df["wt2"])

        if len(price_highs) < 2 or len(osc_highs) < 2:
            return None

        p1, p2 = price_highs[-2], price_highs[-1]
        o1, o2 = osc_highs[-2],   osc_highs[-1]

        if p2 > p1 and o2 < o1:
            return DivergenceResult(
                symbol         = symbol,
                timeframe      = timeframe,
                divergence_type= DivergenceType.BEARISH,
                price_high     = p2,
                price_low      = min(df["low"].iloc[-1], df["low"].iloc[-2]),
                osc_high       = o2,
                osc_low        = min(df["wt2"].iloc[-1], df["wt2"].iloc[-2]),
                confirmed      = self._is_confirmed_bearish(df),
            )
        return None

    # ── Hidden Bullish Divergence ────────────────
    # Precio: higher low / Oscilador: lower low → tendencia alcista oculta

    def _detect_hidden_bullish(
        self,
        df: pd.DataFrame,
        symbol: str,
        timeframe: Timeframe,
    ) -> Optional[DivergenceResult]:
        price_lows = self._find_lows(df["low"])
        osc_lows   = self._find_lows(df["wt2"])

        if len(price_lows) < 2 or len(osc_lows) < 2:
            return None

        p1, p2 = price_lows[-2], price_lows[-1]
        o1, o2 = osc_lows[-2],   osc_lows[-1]

        # Precio hace mínimo más alto (tendencia alcista) pero oscilador más bajo
        if p2 > p1 and o2 < o1:
            return DivergenceResult(
                symbol         = symbol,
                timeframe      = timeframe,
                divergence_type= DivergenceType.HIDDEN_BULLISH,
                price_high     = max(df["high"].iloc[-1], df["high"].iloc[-2]),
                price_low      = p2,
                osc_high       = max(df["wt2"].iloc[-1], df["wt2"].iloc[-2]),
                osc_low        = o2,
                confirmed      = True,  # Hidden divergences son inherentemente confirmadas
            )
        return None

    # ── Hidden Bearish Divergence ────────────────
    # Precio: lower high / Oscilador: higher high → tendencia bajista oculta

    def _detect_hidden_bearish(
        self,
        df: pd.DataFrame,
        symbol: str,
        timeframe: Timeframe,
    ) -> Optional[DivergenceResult]:
        price_highs = self._find_highs(df["high"])
        osc_highs   = self._find_highs(df["wt2"])

        if len(price_highs) < 2 or len(osc_highs) < 2:
            return None

        p1, p2 = price_highs[-2], price_highs[-1]
        o1, o2 = osc_highs[-2],   osc_highs[-1]

        if p2 < p1 and o2 > o1:
            return DivergenceResult(
                symbol         = symbol,
                timeframe      = timeframe,
                divergence_type= DivergenceType.HIDDEN_BEARISH,
                price_high     = p2,
                price_low      = min(df["low"].iloc[-1], df["low"].iloc[-2]),
                osc_high       = o2,
                osc_low        = min(df["wt2"].iloc[-1], df["wt2"].iloc[-2]),
                confirmed      = True,
            )
        return None

    # ── Utilidades de pivotes ────────────────────

    def _find_lows(self, series: pd.Series) -> list[float]:
        """Encuentra mínimos locales (pivotes bajos) en la serie."""
        lows = []
        values = series.values
        for i in range(PIVOT_BARS, len(values) - PIVOT_BARS):
            window = values[i - PIVOT_BARS: i + PIVOT_BARS + 1]
            if values[i] == min(window):
                lows.append(float(values[i]))
        return lows

    def _find_highs(self, series: pd.Series) -> list[float]:
        """Encuentra máximos locales (pivotes altos) en la serie."""
        highs = []
        values = series.values
        for i in range(PIVOT_BARS, len(values) - PIVOT_BARS):
            window = values[i - PIVOT_BARS: i + PIVOT_BARS + 1]
            if values[i] == max(window):
                highs.append(float(values[i]))
        return highs

    def _is_confirmed_bullish(self, df: pd.DataFrame) -> bool:
        """Confirmación adicional: última vela cierra por encima de la anterior."""
        return df["close"].iloc[-1] > df["close"].iloc[-2]

    def _is_confirmed_bearish(self, df: pd.DataFrame) -> bool:
        """Confirmación adicional: última vela cierra por debajo de la anterior."""
        return df["close"].iloc[-1] < df["close"].iloc[-2]

"""
TerminalCrypto · VMC Core Engine · multi_timeframe_analyzer.py

Analiza señales en las tres temporalidades y determina la jerarquía final:

  A+  →  Señal en 1D + 1W + 1M + contexto favorable
  A   →  Señal en 1D + 1W
  B   →  Señal únicamente en 1D
  C   →  Señal sin confirmación multitemporal

Esta es la lógica central de priorización de oportunidades.
"""

from __future__ import annotations

from typing import Optional

import pandas as pd

from .models import (
    MultiTimeframeResult,
    SignalResult,
    SignalHierarchy,
    Timeframe,
    DivergenceType,
)
from .calculator      import VMCCalculator
from .signal_detector import VMCSignalDetector
from .divergence_detector import VMCDivergenceDetector


class MultiTimeframeAnalyzer:
    """
    Orquesta el análisis completo de un activo en las tres temporalidades.

    Recibe DataFrames OHLCV por temporalidad y devuelve un
    MultiTimeframeResult con jerarquía y conviction score calculados.
    """

    def __init__(self) -> None:
        self._calculator  = VMCCalculator()
        self._signal_det  = VMCSignalDetector()
        self._div_det     = VMCDivergenceDetector()

    def analyze(
        self,
        symbol:    str,
        df_daily:  pd.DataFrame,
        df_weekly: Optional[pd.DataFrame] = None,
        df_monthly: Optional[pd.DataFrame] = None,
    ) -> MultiTimeframeResult:
        """
        Análisis completo multitemporal de un activo.

        Args:
            symbol:     Ticker del activo (ej: "BTC", "ETH", "SOL")
            df_daily:   OHLCV diario  (mínimo 80 velas)
            df_weekly:  OHLCV semanal (mínimo 80 velas, opcional)
            df_monthly: OHLCV mensual (mínimo 80 velas, opcional)

        Returns:
            MultiTimeframeResult con jerarquía y conviction calculados.
        """
        result = MultiTimeframeResult(symbol=symbol)

        # ── Análisis diario (obligatorio) ────────
        result.daily = self._analyze_timeframe(
            df_daily, symbol, Timeframe.DAILY
        )

        # ── Análisis semanal ─────────────────────
        if df_weekly is not None and not df_weekly.empty:
            result.weekly = self._analyze_timeframe(
                df_weekly, symbol, Timeframe.WEEKLY
            )

        # ── Análisis mensual ─────────────────────
        if df_monthly is not None and not df_monthly.empty:
            result.monthly = self._analyze_timeframe(
                df_monthly, symbol, Timeframe.MONTHLY
            )

        # ── Determinar jerarquía ─────────────────
        result.hierarchy = self._determine_hierarchy(result)

        # ── Calcular conviction final ─────────────
        result.conviction = self._calculate_mtf_conviction(result)

        # ── Propagar jerarquía y conviction a señal diaria ──
        if result.daily:
            result.daily.hierarchy  = result.hierarchy
            result.daily.conviction = result.conviction

        return result

    # ── Análisis de una temporalidad ─────────────

    def _analyze_timeframe(
        self,
        df:        pd.DataFrame,
        symbol:    str,
        timeframe: Timeframe,
    ) -> Optional[SignalResult]:
        """Calcula VMC, detecta señal y divergencia para una temporalidad."""
        try:
            df_calc = self._calculator.calculate(df)

            signal = self._signal_det.detect(df_calc, symbol, timeframe)
            if signal is None:
                return None

            # Enriquecer señal con divergencia si existe
            divergence = self._div_det.detect(df_calc, symbol, timeframe)
            if divergence:
                signal.divergence = divergence.divergence_type
                # Bonus de conviction por divergencia confirmada
                if divergence.confirmed:
                    signal.conviction = min(signal.conviction + 10.0, 65.0)

            return signal

        except (ValueError, KeyError):
            return None

    # ── Lógica de jerarquía (PRD §Jerarquía de Señales) ─────────────

    def _determine_hierarchy(self, result: MultiTimeframeResult) -> SignalHierarchy:
        """
        Implementa exactamente las reglas del PRD:

          A+ → Daily + Weekly + Monthly activos
          A  → Daily + Weekly activos
          B  → Solo Daily activo
          C  → Señal sin confirmación (caso que no debería llegar aquí,
                pero se preserva para señales muy débiles)
        """
        if result.has_daily and result.has_weekly and result.has_monthly:
            return SignalHierarchy.A_PLUS

        if result.has_daily and result.has_weekly:
            return SignalHierarchy.A

        if result.has_daily:
            return SignalHierarchy.B

        return SignalHierarchy.C

    # ── Conviction multitemporal ─────────────────

    def _calculate_mtf_conviction(self, result: MultiTimeframeResult) -> float:
        """
        Combina los conviction individuales con pesos por temporalidad.

        Pesos:
          Mensual  → 40%  (tendencia macro)
          Semanal  → 35%  (tendencia intermedia)
          Diario   → 25%  (timing de entrada)

        Bonus por jerarquía:
          A+  → +15 puntos
          A   → +8  puntos
          B   → +0  puntos
          C   → -10 puntos
        """
        weighted = 0.0
        total_weight = 0.0

        if result.has_daily and result.daily:
            weighted    += result.daily.conviction * 0.25
            total_weight += 0.25

        if result.has_weekly and result.weekly:
            weighted    += result.weekly.conviction * 0.35
            total_weight += 0.35

        if result.has_monthly and result.monthly:
            weighted    += result.monthly.conviction * 0.40
            total_weight += 0.40

        if total_weight == 0:
            return 0.0

        base = weighted / total_weight

        # Bonus de jerarquía
        hierarchy_bonus = {
            SignalHierarchy.A_PLUS: 15.0,
            SignalHierarchy.A:       8.0,
            SignalHierarchy.B:       0.0,
            SignalHierarchy.C:     -10.0,
        }
        final = base + hierarchy_bonus.get(result.hierarchy, 0.0)

        return round(max(0.0, min(final, 75.0)), 2)  # cap en 75; contexto agrega hasta 25

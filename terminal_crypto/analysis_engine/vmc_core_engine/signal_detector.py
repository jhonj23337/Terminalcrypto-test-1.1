"""
TerminalCrypto · VMC Core Engine · signal_detector.py

Detecta señales Buy y Sell a partir de los valores calculados del VMC.
Toda señal debe originarse en el VMC Cipher B. Sin excepciones.
"""

from __future__ import annotations

from typing import Optional

import pandas as pd

from .models import (
    SignalType,
    SignalResult,
    SignalHierarchy,
    Timeframe,
    MomentumZone,
    DivergenceType,
)
from .calculator import OS_LEVEL_1, OS_LEVEL_2, OB_LEVEL_1, OB_LEVEL_2


class VMCSignalDetector:
    """
    Detecta señales de compra y venta basadas en:
      1. Cruce de Wave Trend (wt1 sobre wt2)
      2. Zona de momentum (oversold para buy, overbought para sell)
      3. Confirmación de MFI
      4. Momentum shift (cambio de tendencia)
    """

    def detect(
        self,
        df: pd.DataFrame,
        symbol: str,
        timeframe: Timeframe,
    ) -> Optional[SignalResult]:
        """
        Analiza la última vela del DataFrame calculado.
        Devuelve una SignalResult si hay señal válida, None si no hay.
        """
        if df.empty or len(df) < 3:
            return None

        last   = df.iloc[-1]
        prev   = df.iloc[-2]

        signal_type = self._detect_signal_type(last, prev)
        if signal_type is None:
            return None

        conviction = self._calculate_base_conviction(last, signal_type)
        if conviction < 20.0:
            return None

        return SignalResult(
            symbol      = symbol,
            timeframe   = timeframe,
            signal_type = signal_type,
            divergence  = DivergenceType.NONE,
            hierarchy   = SignalHierarchy.C,  # Se actualiza en MultiTimeframeAnalyzer
            conviction  = conviction,
            price       = float(last["close"]),
            wt1         = float(last["wt1"]),
            wt2         = float(last["wt2"]),
            mfi         = float(last["mfi"]),
            notes       = self._build_notes(last, signal_type),
        )

    # ── Detección de tipo de señal ───────────────

    def _detect_signal_type(
        self,
        last: pd.Series,
        prev: pd.Series,
    ) -> Optional[SignalType]:
        """
        Reglas de detección según lógica VMC Cipher B:

        BUY:
          - Cruce alcista (wt1 cruza sobre wt2) en zona oversold
          - wt2 <= -60 (oversold nivel 1)
          - MFI confirma presión compradora (mfi > 0)

        SELL:
          - Cruce bajista (wt1 cruza bajo wt2) en zona overbought
          - wt2 >= 60 (overbought nivel 1)
          - MFI confirma presión vendedora (mfi < 0)
        """
        is_cross_up   = bool(last.get("cross_up",   False))
        is_cross_down = bool(last.get("cross_down",  False))

        wt2 = float(last["wt2"])
        mfi = float(last["mfi"])

        # Señal BUY
        if (
            is_cross_up
            and wt2 <= OS_LEVEL_2           # zona oversold
            and mfi > 0                     # presión compradora
        ):
            return SignalType.BUY

        # Señal BUY fuerte (zona oversold nivel 1)
        if (
            is_cross_up
            and wt2 <= OS_LEVEL_1
        ):
            return SignalType.BUY

        # Señal SELL
        if (
            is_cross_down
            and wt2 >= OB_LEVEL_2           # zona overbought
            and mfi < 0                     # presión vendedora
        ):
            return SignalType.SELL

        # Señal SELL fuerte (zona overbought nivel 1)
        if (
            is_cross_down
            and wt2 >= OB_LEVEL_1
        ):
            return SignalType.SELL

        # Momentum shift: cruce sin estar en zona extrema pero con MFI fuerte
        if is_cross_up and mfi > 40:
            return SignalType.BUY
        if is_cross_down and mfi < -40:
            return SignalType.SELL

        return None

    # ── Conviction base (se enriquece en ConvictionScoreEngine) ─────

    def _calculate_base_conviction(
        self,
        last: pd.Series,
        signal_type: SignalType,
    ) -> float:
        """
        Conviction base calculado solo con valores VMC.
        Rango: 0–100. El ConvictionScoreEngine añade el resto de factores.
        """
        score = 0.0
        wt2   = float(last["wt2"])
        mfi   = float(last["mfi"])

        if signal_type == SignalType.BUY:
            # Profundidad en zona oversold → más conviction
            if wt2 <= OS_LEVEL_1:
                score += 40.0
            elif wt2 <= OS_LEVEL_2:
                score += 25.0
            else:
                score += 10.0

            # Confirmación MFI
            if mfi > 50:
                score += 20.0
            elif mfi > 20:
                score += 10.0
            elif mfi > 0:
                score += 5.0

            # Fuerza del cruce
            wt_cross = float(last.get("wt_cross", 0))
            score += min(abs(wt_cross) * 0.5, 15.0)

        elif signal_type == SignalType.SELL:
            if wt2 >= OB_LEVEL_1:
                score += 40.0
            elif wt2 >= OB_LEVEL_2:
                score += 25.0
            else:
                score += 10.0

            if mfi < -50:
                score += 20.0
            elif mfi < -20:
                score += 10.0
            elif mfi < 0:
                score += 5.0

            wt_cross = float(last.get("wt_cross", 0))
            score += min(abs(wt_cross) * 0.5, 15.0)

        return round(min(score, 65.0), 2)  # máx 65 desde aquí; 35 del contexto

    # ── Notas descriptivas ───────────────────────

    def _build_notes(self, last: pd.Series, signal_type: SignalType) -> str:
        parts = []
        wt2 = float(last["wt2"])
        mfi = float(last["mfi"])

        if signal_type == SignalType.BUY:
            if wt2 <= OS_LEVEL_1:
                parts.append("Oversold extremo")
            elif wt2 <= OS_LEVEL_2:
                parts.append("Oversold")
            if mfi > 40:
                parts.append("MFI fuerte alcista")
        else:
            if wt2 >= OB_LEVEL_1:
                parts.append("Overbought extremo")
            elif wt2 >= OB_LEVEL_2:
                parts.append("Overbought")
            if mfi < -40:
                parts.append("MFI fuerte bajista")

        return " · ".join(parts) if parts else "Cruce VMC"

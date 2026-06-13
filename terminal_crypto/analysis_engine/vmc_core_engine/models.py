"""
TerminalCrypto · VMC Core Engine · models.py
Tipos de datos y estructuras usadas por todo el motor de análisis.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional


# ──────────────────────────────────────────────
# Enumeraciones
# ──────────────────────────────────────────────

class Timeframe(str, Enum):
    DAILY   = "1D"
    WEEKLY  = "1W"
    MONTHLY = "1M"


class SignalType(str, Enum):
    BUY  = "buy"
    SELL = "sell"


class DivergenceType(str, Enum):
    BULLISH        = "bullish"
    BEARISH        = "bearish"
    HIDDEN_BULLISH = "hidden_bullish"
    HIDDEN_BEARISH = "hidden_bearish"
    NONE           = "none"


class SignalHierarchy(str, Enum):
    """
    A+: señal en 1D + 1W + 1M + contexto favorable  → máxima prioridad
    A : señal en 1D + 1W
    B : señal únicamente en 1D
    C : señal sin confirmación multitemporal
    """
    A_PLUS = "A+"
    A      = "A"
    B      = "B"
    C      = "C"


class MomentumZone(str, Enum):
    """Zonas del oscilador VMC (wave trend)."""
    OVERSOLD       = "oversold"        # wt2 < -60
    OVERSOLD_MID   = "oversold_mid"    # wt2 entre -60 y -40
    NEUTRAL        = "neutral"
    OVERBOUGHT_MID = "overbought_mid"  # wt2 entre 40 y 60
    OVERBOUGHT     = "overbought"      # wt2 > 60


# ──────────────────────────────────────────────
# Estructuras de datos
# ──────────────────────────────────────────────

@dataclass
class VMCIndicatorValues:
    """
    Valores calculados del indicador VMC Cipher B para una vela.
    wt1/wt2 = Wave Trend; mfi = Money Flow Index adaptado.
    """
    timestamp:  datetime
    close:      float
    wt1:        float           # Wave Trend 1 (lead)
    wt2:        float           # Wave Trend 2 (lag / señal)
    wt_cross:   Optional[float] # diferencia wt1 - wt2
    mfi:        float           # Money Flow Index
    hlc3:       float           # (high + low + close) / 3
    momentum_zone: MomentumZone = MomentumZone.NEUTRAL


@dataclass
class SignalResult:
    """
    Señal detectada por el VMC Core Engine sobre un activo.
    Es la unidad fundamental de información del sistema.
    """
    symbol:         str
    timeframe:      Timeframe
    signal_type:    SignalType
    divergence:     DivergenceType
    hierarchy:      SignalHierarchy
    conviction:     float              # 0.0 – 100.0
    price:          float
    wt1:            float
    wt2:            float
    mfi:            float
    detected_at:    datetime = field(default_factory=datetime.utcnow)
    is_active:      bool = True
    notes:          str = ""

    def __str__(self) -> str:
        return (
            f"[{self.hierarchy.value}] {self.symbol} {self.timeframe.value} "
            f"| {self.signal_type.value.upper()} "
            f"| Div: {self.divergence.value} "
            f"| Conv: {self.conviction:.1f} "
            f"| Price: {self.price:.4f}"
        )


@dataclass
class DivergenceResult:
    """Resultado de detección de divergencia entre precio y oscilador."""
    symbol:          str
    timeframe:       Timeframe
    divergence_type: DivergenceType
    price_high:      float
    price_low:       float
    osc_high:        float
    osc_low:         float
    detected_at:     datetime = field(default_factory=datetime.utcnow)
    confirmed:       bool = False


@dataclass
class MultiTimeframeResult:
    """
    Resultado del análisis combinado en las tres temporalidades.
    Determina la jerarquía final de la señal.
    """
    symbol:         str
    daily:          Optional[SignalResult]   = None
    weekly:         Optional[SignalResult]   = None
    monthly:        Optional[SignalResult]   = None
    hierarchy:      SignalHierarchy          = SignalHierarchy.C
    conviction:     float                    = 0.0
    analyzed_at:    datetime                 = field(default_factory=datetime.utcnow)

    @property
    def has_daily(self) -> bool:
        return self.daily is not None and self.daily.is_active

    @property
    def has_weekly(self) -> bool:
        return self.weekly is not None and self.weekly.is_active

    @property
    def has_monthly(self) -> bool:
        return self.monthly is not None and self.monthly.is_active

    @property
    def confirmed_timeframes(self) -> int:
        return sum([self.has_daily, self.has_weekly, self.has_monthly])

"""
TerminalCrypto · VMC Core Engine · calculator.py

Replica la lógica del indicador VMC Cipher B (Pine Script) en Python.
NO se usa ningún indicador alternativo. Esta es la fuente única de señales.

Lógica original Pine Script (referencia):
    n1  = 10        // channel length
    n2  = 21        // average length
    obLevel1 = 60
    osLevel1 = -60
    ap  = hlc3
    esa = ema(ap, n1)
    d   = ema(abs(ap - esa), n1)
    ci  = (ap - esa) / (0.015 * d)
    tci = ema(ci, n2)
    wt1 = tci
    wt2 = sma(wt1, 4)
    wtCross    = crossover(wt2, wt1)
    wtCrossUp  = wt2 - wt1
    wtOversold = wt2 <= osLevel1
    mfi_value  = custom money flow derivado de hlc3 + volume
"""

from __future__ import annotations

import pandas as pd
import numpy as np
from typing import Optional

from .models import VMCIndicatorValues, MomentumZone


# ──────────────────────────────────────────────
# Constantes del indicador (Pine Script)
# ──────────────────────────────────────────────

CHANNEL_LENGTH: int   = 10      # n1
AVERAGE_LENGTH: int   = 21      # n2
WT2_SMOOTH:     int   = 4       # suavizado de wt2
MFI_PERIOD:     int   = 60      # período Money Flow
OB_LEVEL_1:     float = 60.0    # overbought nivel 1
OB_LEVEL_2:     float = 53.0    # overbought nivel 2
OS_LEVEL_1:     float = -60.0   # oversold nivel 1
OS_LEVEL_2:     float = -53.0   # oversold nivel 2


class VMCCalculator:
    """
    Calcula todos los valores del VMC Cipher B sobre un DataFrame OHLCV.

    Uso:
        calc = VMCCalculator()
        df   = calc.calculate(ohlcv_df)
        vals = calc.get_latest_values(df)
    """

    # ── API pública ──────────────────────────────

    def calculate(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Recibe DataFrame con columnas: open, high, low, close, volume.
        Devuelve el mismo DataFrame enriquecido con columnas VMC.

        Columnas agregadas:
            hlc3, esa, d, ci, wt1, wt2, wt_cross
            mfi, momentum_zone
        """
        self._validate_input(df)
        df = df.copy()

        df = self._calculate_wave_trend(df)
        df = self._calculate_mfi(df)
        df = self._calculate_momentum_zone(df)
        df = self._calculate_crosses(df)

        return df

    def get_latest_values(self, df: pd.DataFrame) -> Optional[VMCIndicatorValues]:
        """Extrae los valores de la última vela calculada."""
        if df.empty or "wt1" not in df.columns:
            return None

        row = df.iloc[-1]
        return VMCIndicatorValues(
            timestamp     = row.name if isinstance(row.name, pd.Timestamp) else pd.Timestamp.utcnow(),
            close         = float(row["close"]),
            wt1           = float(row["wt1"]),
            wt2           = float(row["wt2"]),
            wt_cross      = float(row["wt_cross"]) if not pd.isna(row["wt_cross"]) else None,
            mfi           = float(row["mfi"]),
            hlc3          = float(row["hlc3"]),
            momentum_zone = MomentumZone(row["momentum_zone"]),
        )

    # ── Wave Trend (núcleo del indicador) ────────

    def _calculate_wave_trend(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Replica exacta del cálculo Wave Trend del Pine Script.

        ap  = hlc3
        esa = ema(ap, n1)
        d   = ema(|ap - esa|, n1)
        ci  = (ap - esa) / (0.015 * d)
        wt1 = ema(ci, n2)
        wt2 = sma(wt1, 4)
        """
        df["hlc3"] = (df["high"] + df["low"] + df["close"]) / 3.0

        # EMA del precio típico
        df["esa"] = df["hlc3"].ewm(
            span=CHANNEL_LENGTH, adjust=False
        ).mean()

        # EMA de la desviación absoluta
        df["d"] = (df["hlc3"] - df["esa"]).abs().ewm(
            span=CHANNEL_LENGTH, adjust=False
        ).mean()

        # Commodity Channel Index adaptado
        df["ci"] = (df["hlc3"] - df["esa"]) / (0.015 * df["d"])

        # Wave Trend 1: EMA del CI
        df["wt1"] = df["ci"].ewm(
            span=AVERAGE_LENGTH, adjust=False
        ).mean()

        # Wave Trend 2: SMA de wt1 (suavizado)
        df["wt2"] = df["wt1"].rolling(window=WT2_SMOOTH).mean()

        return df

    # ── Money Flow Index (adaptado VMC) ──────────

    def _calculate_mfi(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Calcula el MFI adaptado del VMC Cipher B.
        Usa hlc3 y volume para determinar presión compradora/vendedora.
        """
        df["mf"]        = df["hlc3"] * df["volume"]
        df["mf_pos"]    = df["mf"].where(df["hlc3"] > df["hlc3"].shift(1), 0.0)
        df["mf_neg"]    = df["mf"].where(df["hlc3"] < df["hlc3"].shift(1), 0.0)

        mf_pos_sum = df["mf_pos"].rolling(window=MFI_PERIOD).sum()
        mf_neg_sum = df["mf_neg"].rolling(window=MFI_PERIOD).sum()

        # Normalizar entre -100 y 100 (convención VMC)
        total = mf_pos_sum + mf_neg_sum
        df["mfi"] = ((mf_pos_sum - mf_neg_sum) / total.replace(0, np.nan) * 100).fillna(0)

        # Limpiar columnas auxiliares
        df.drop(columns=["mf", "mf_pos", "mf_neg"], inplace=True)

        return df

    # ── Zonas de momentum ────────────────────────

    def _calculate_momentum_zone(self, df: pd.DataFrame) -> pd.DataFrame:
        """Clasifica cada vela en su zona de momentum según wt2."""
        conditions = [
            df["wt2"] <= OS_LEVEL_1,
            (df["wt2"] > OS_LEVEL_1) & (df["wt2"] <= OS_LEVEL_2),
            (df["wt2"] >= OS_LEVEL_2) & (df["wt2"] < OB_LEVEL_2),
            (df["wt2"] >= OB_LEVEL_2) & (df["wt2"] < OB_LEVEL_1),
            df["wt2"] >= OB_LEVEL_1,
        ]
        choices = [
            MomentumZone.OVERSOLD.value,
            MomentumZone.OVERSOLD_MID.value,
            MomentumZone.NEUTRAL.value,
            MomentumZone.OVERBOUGHT_MID.value,
            MomentumZone.OVERBOUGHT.value,
        ]
        df["momentum_zone"] = np.select(conditions, choices, default=MomentumZone.NEUTRAL.value)
        return df

    # ── Cruces de Wave Trend ──────────────────────

    def _calculate_crosses(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Detecta cruces de wt1 sobre wt2 (señales de entrada/salida).
        wt_cross > 0 → wt1 cruzó hacia arriba (señal alcista)
        wt_cross < 0 → wt1 cruzó hacia abajo (señal bajista)
        """
        df["wt_cross"] = df["wt1"] - df["wt2"]

        # Cruce alcista: wt_cross cambia de negativo a positivo
        df["cross_up"] = (
            (df["wt_cross"] > 0) &
            (df["wt_cross"].shift(1) <= 0)
        )
        # Cruce bajista: wt_cross cambia de positivo a negativo
        df["cross_down"] = (
            (df["wt_cross"] < 0) &
            (df["wt_cross"].shift(1) >= 0)
        )
        return df

    # ── Validación ───────────────────────────────

    @staticmethod
    def _validate_input(df: pd.DataFrame) -> None:
        required = {"open", "high", "low", "close", "volume"}
        missing  = required - set(df.columns)
        if missing:
            raise ValueError(f"DataFrame falta columnas: {missing}")
        if len(df) < max(CHANNEL_LENGTH, AVERAGE_LENGTH, MFI_PERIOD) + 10:
            raise ValueError(
                f"Se necesitan al menos "
                f"{max(CHANNEL_LENGTH, AVERAGE_LENGTH, MFI_PERIOD) + 10} "
                f"velas para calcular VMC correctamente."
            )

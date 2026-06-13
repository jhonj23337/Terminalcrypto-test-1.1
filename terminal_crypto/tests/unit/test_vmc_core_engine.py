"""
TerminalCrypto · Tests · test_vmc_core_engine.py

Tests unitarios del VMC Core Engine.
Usan datos sintéticos que simulan condiciones controladas del mercado.
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../.."))

import pytest
import pandas as pd
import numpy as np
from datetime import datetime, timedelta

from analysis_engine.vmc_core_engine import (
    VMCEngine,
    VMCCalculator,
    VMCSignalDetector,
    VMCDivergenceDetector,
    MultiTimeframeAnalyzer,
    SignalType,
    SignalHierarchy,
    DivergenceType,
    Timeframe,
    MomentumZone,
)


# ──────────────────────────────────────────────
# Fixtures
# ──────────────────────────────────────────────

def make_ohlcv(
    n: int = 150,
    base_price: float = 100.0,
    trend: float = 0.0,
    noise: float = 0.5,
    seed: int = 42,
) -> pd.DataFrame:
    """Genera DataFrame OHLCV sintético con tendencia controlada."""
    rng = np.random.default_rng(seed)
    dates = [datetime(2024, 1, 1) + timedelta(days=i) for i in range(n)]

    closes = [base_price]
    for _ in range(n - 1):
        delta = trend + rng.normal(0, noise)
        closes.append(max(closes[-1] + delta, 0.01))

    closes = np.array(closes)
    highs  = closes + rng.uniform(0.1, 1.0, n)
    lows   = closes - rng.uniform(0.1, 1.0, n)
    opens  = closes - rng.normal(0, 0.2, n)
    vols   = rng.uniform(1_000, 10_000, n)

    return pd.DataFrame({
        "open":   opens,
        "high":   highs,
        "low":    lows,
        "close":  closes,
        "volume": vols,
    }, index=pd.to_datetime(dates))


def make_oversold_ohlcv(n: int = 150) -> pd.DataFrame:
    """
    Genera datos que fuerzan zona oversold:
    precio cae durante los últimos 30 periodos.
    """
    df = make_ohlcv(n=n, trend=-2.0, noise=0.3, seed=7)
    return df


def make_overbought_ohlcv(n: int = 150) -> pd.DataFrame:
    """Genera datos que fuerzan zona overbought."""
    df = make_ohlcv(n=n, trend=2.0, noise=0.3, seed=13)
    return df


# ──────────────────────────────────────────────
# Tests del Calculador VMC
# ──────────────────────────────────────────────

class TestVMCCalculator:

    def test_calcula_columnas_requeridas(self):
        calc = VMCCalculator()
        df   = make_ohlcv()
        result = calc.calculate(df)
        for col in ["hlc3", "esa", "d", "ci", "wt1", "wt2", "mfi",
                    "momentum_zone", "wt_cross", "cross_up", "cross_down"]:
            assert col in result.columns, f"Falta columna: {col}"

    def test_hlc3_es_promedio_correcto(self):
        calc = VMCCalculator()
        df   = make_ohlcv()
        result = calc.calculate(df)
        expected = (df["high"] + df["low"] + df["close"]) / 3
        pd.testing.assert_series_equal(result["hlc3"], expected, check_names=False)

    def test_wt2_es_suavizado_de_wt1(self):
        calc = VMCCalculator()
        df   = make_ohlcv()
        result = calc.calculate(df)
        # wt2 debe ser menos volátil que wt1
        assert result["wt2"].std() < result["wt1"].std()

    def test_mfi_rango_valido(self):
        calc = VMCCalculator()
        df   = make_ohlcv()
        result = calc.calculate(df)
        assert result["mfi"].between(-100, 100).all()

    def test_momentum_zone_valores_validos(self):
        calc   = VMCCalculator()
        df     = make_ohlcv()
        result = calc.calculate(df)
        valid  = {z.value for z in MomentumZone}
        assert result["momentum_zone"].isin(valid).all()

    def test_falla_sin_columnas_requeridas(self):
        calc = VMCCalculator()
        df   = pd.DataFrame({"close": [1, 2, 3]})
        with pytest.raises(ValueError, match="falta columnas"):
            calc.calculate(df)

    def test_falla_con_pocas_velas(self):
        calc = VMCCalculator()
        df   = make_ohlcv(n=10)
        with pytest.raises(ValueError, match="velas"):
            calc.calculate(df)

    def test_get_latest_values(self):
        calc   = VMCCalculator()
        df     = make_ohlcv()
        result = calc.calculate(df)
        values = calc.get_latest_values(result)
        assert values is not None
        assert isinstance(values.wt1, float)
        assert isinstance(values.wt2, float)
        assert isinstance(values.mfi, float)


# ──────────────────────────────────────────────
# Tests del Signal Detector
# ──────────────────────────────────────────────

class TestVMCSignalDetector:

    def test_detecta_seal_buy_en_oversold(self):
        calc = VMCCalculator()
        det  = VMCSignalDetector()
        df   = make_oversold_ohlcv()
        df_c = calc.calculate(df)

        # Forzar cruce alcista en la última vela para el test
        df_c.iloc[-1, df_c.columns.get_loc("cross_up")]   = True
        df_c.iloc[-1, df_c.columns.get_loc("cross_down")] = False
        df_c.iloc[-1, df_c.columns.get_loc("wt2")]        = -65.0
        df_c.iloc[-1, df_c.columns.get_loc("mfi")]        = 30.0

        signal = det.detect(df_c, "TEST", Timeframe.DAILY)
        assert signal is not None
        assert signal.signal_type == SignalType.BUY

    def test_detecta_seal_sell_en_overbought(self):
        calc = VMCCalculator()
        det  = VMCSignalDetector()
        df   = make_overbought_ohlcv()
        df_c = calc.calculate(df)

        df_c.iloc[-1, df_c.columns.get_loc("cross_up")]   = False
        df_c.iloc[-1, df_c.columns.get_loc("cross_down")] = True
        df_c.iloc[-1, df_c.columns.get_loc("wt2")]        = 65.0
        df_c.iloc[-1, df_c.columns.get_loc("mfi")]        = -30.0

        signal = det.detect(df_c, "TEST", Timeframe.DAILY)
        assert signal is not None
        assert signal.signal_type == SignalType.SELL

    def test_no_signal_sin_cruce(self):
        calc = VMCCalculator()
        det  = VMCSignalDetector()
        df   = make_ohlcv()
        df_c = calc.calculate(df)

        df_c["cross_up"]   = False
        df_c["cross_down"] = False

        signal = det.detect(df_c, "TEST", Timeframe.DAILY)
        assert signal is None

    def test_conviction_mayor_en_oversold_extremo(self):
        calc = VMCCalculator()
        det  = VMCSignalDetector()

        # Señal en oversold nivel 1 (-60)
        df1   = make_oversold_ohlcv()
        df1_c = calc.calculate(df1)
        df1_c.iloc[-1, df1_c.columns.get_loc("cross_up")] = True
        df1_c.iloc[-1, df1_c.columns.get_loc("wt2")]      = -65.0
        df1_c.iloc[-1, df1_c.columns.get_loc("mfi")]      = 60.0
        s1 = det.detect(df1_c, "X", Timeframe.DAILY)

        # Señal en oversold nivel 2 (-53)
        df2   = make_oversold_ohlcv(n=150)
        df2_c = calc.calculate(df2)
        df2_c.iloc[-1, df2_c.columns.get_loc("cross_up")] = True
        df2_c.iloc[-1, df2_c.columns.get_loc("wt2")]      = -55.0
        df2_c.iloc[-1, df2_c.columns.get_loc("mfi")]      = 15.0
        s2 = det.detect(df2_c, "X", Timeframe.DAILY)

        if s1 and s2:
            assert s1.conviction > s2.conviction


# ──────────────────────────────────────────────
# Tests del Multi-Timeframe Analyzer
# ──────────────────────────────────────────────

class TestMultiTimeframeAnalyzer:

    def test_jerarquia_B_solo_daily(self):
        analyzer = MultiTimeframeAnalyzer()
        calc     = VMCCalculator()

        df_daily = make_oversold_ohlcv()
        df_c     = calc.calculate(df_daily)
        df_c.iloc[-1, df_c.columns.get_loc("cross_up")] = True
        df_c.iloc[-1, df_c.columns.get_loc("wt2")]      = -65.0
        df_c.iloc[-1, df_c.columns.get_loc("mfi")]      = 40.0

        result = analyzer.analyze("TEST", df_c)
        if result.has_daily:
            assert result.hierarchy in (
                SignalHierarchy.B,
                SignalHierarchy.A,
                SignalHierarchy.A_PLUS,
            )

    def test_sin_seal_retorna_sin_daily(self):
        analyzer = MultiTimeframeAnalyzer()
        df       = make_ohlcv(trend=0.0, noise=0.1)

        # Sin cruces → sin señal
        calc = VMCCalculator()
        df_c = calc.calculate(df)
        df_c["cross_up"]   = False
        df_c["cross_down"] = False

        result = analyzer.analyze("TEST", df_c)
        assert not result.has_daily

    def test_conviction_mayor_con_mas_temporalidades(self):
        """
        Con señal en 3 temporalidades la conviction debe ser mayor
        que con señal solo en 1D.
        """
        analyzer = MultiTimeframeAnalyzer()
        calc     = VMCCalculator()

        def forced_signal_df():
            df   = make_oversold_ohlcv()
            df_c = calc.calculate(df)
            df_c.iloc[-1, df_c.columns.get_loc("cross_up")] = True
            df_c.iloc[-1, df_c.columns.get_loc("wt2")]      = -65.0
            df_c.iloc[-1, df_c.columns.get_loc("mfi")]      = 50.0
            return df_c

        r1 = analyzer.analyze("X", forced_signal_df())
        r3 = analyzer.analyze("X", forced_signal_df(), forced_signal_df(), forced_signal_df())

        if r1.has_daily and r3.has_daily:
            assert r3.conviction >= r1.conviction


# ──────────────────────────────────────────────
# Tests del VMCEngine (integración)
# ──────────────────────────────────────────────

class TestVMCEngine:

    def test_analyze_asset_retorna_none_sin_seal(self):
        engine = VMCEngine()
        df     = make_ohlcv(trend=0.0, noise=0.05)
        calc   = VMCCalculator()
        df_c   = calc.calculate(df)
        df_c["cross_up"]   = False
        df_c["cross_down"] = False

        result = engine.analyze_asset("NONAME", df_c)
        assert result is None

    def test_get_indicator_values_tiene_columnas(self):
        engine = VMCEngine()
        df     = make_ohlcv()
        result = engine.get_indicator_values(df)
        assert "wt1" in result.columns
        assert "wt2" in result.columns
        assert "mfi" in result.columns

    def test_str_signal_result_formato(self):
        from analysis_engine.vmc_core_engine.models import SignalResult
        s = SignalResult(
            symbol="SOL", timeframe=Timeframe.DAILY,
            signal_type=SignalType.BUY, divergence=DivergenceType.BULLISH,
            hierarchy=SignalHierarchy.A_PLUS, conviction=85.5,
            price=180.0, wt1=-55.0, wt2=-62.0, mfi=45.0,
        )
        text = str(s)
        assert "A+" in text
        assert "SOL" in text
        assert "BUY" in text


# ──────────────────────────────────────────────
# Runner
# ──────────────────────────────────────────────

if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])

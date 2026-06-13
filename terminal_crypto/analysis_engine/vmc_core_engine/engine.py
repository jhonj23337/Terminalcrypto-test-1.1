"""
TerminalCrypto · VMC Core Engine · engine.py

Punto de entrada principal del motor VMC.
Orquesta calculator → signal_detector → divergence_detector → multi_timeframe_analyzer.

Uso típico:
    engine = VMCEngine()
    result = engine.analyze_asset(
        symbol    = "SOL",
        df_daily  = df_1d,
        df_weekly = df_1w,
        df_monthly= df_1m,
    )
    print(result)
"""

from __future__ import annotations

from typing import Optional
import pandas as pd

from .models                  import MultiTimeframeResult, SignalResult, Timeframe
from .multi_timeframe_analyzer import MultiTimeframeAnalyzer
from .calculator               import VMCCalculator


class VMCEngine:
    """
    Interfaz principal del motor VMC Cipher B.

    Todos los demás módulos del sistema consumen este engine.
    Nunca deben acceder directamente a calculator o signal_detector.
    """

    def __init__(self) -> None:
        self._mtf_analyzer = MultiTimeframeAnalyzer()
        self._calculator   = VMCCalculator()

    # ── API principal ────────────────────────────

    def analyze_asset(
        self,
        symbol:     str,
        df_daily:   pd.DataFrame,
        df_weekly:  Optional[pd.DataFrame] = None,
        df_monthly: Optional[pd.DataFrame] = None,
    ) -> Optional[MultiTimeframeResult]:
        """
        Análisis completo de un activo. Devuelve None si no hay señal activa.

        Args:
            symbol:     Símbolo del activo (ej: "BTC", "ETH", "SOL")
            df_daily:   DataFrame OHLCV diario
            df_weekly:  DataFrame OHLCV semanal (opcional pero recomendado)
            df_monthly: DataFrame OHLCV mensual (opcional)

        Returns:
            MultiTimeframeResult si hay señal, None si no hay.
        """
        try:
            result = self._mtf_analyzer.analyze(
                symbol     = symbol,
                df_daily   = df_daily,
                df_weekly  = df_weekly,
                df_monthly = df_monthly,
            )

            # Solo retornar si hay señal válida en al menos 1D
            if not result.has_daily:
                return None

            return result

        except Exception as exc:
            # Log en producción — aquí solo propagamos
            raise RuntimeError(f"VMCEngine error en {symbol}: {exc}") from exc

    def get_indicator_values(
        self,
        df: pd.DataFrame,
    ) -> pd.DataFrame:
        """
        Calcula y devuelve el DataFrame completo con columnas VMC.
        Útil para visualización en el dashboard.
        """
        return self._calculator.calculate(df)

    def analyze_single_timeframe(
        self,
        symbol:    str,
        df:        pd.DataFrame,
        timeframe: Timeframe = Timeframe.DAILY,
    ) -> Optional[SignalResult]:
        """
        Análisis de una sola temporalidad.
        Útil para Signal Radar y escaneos rápidos.
        """
        result = self._mtf_analyzer.analyze(
            symbol   = symbol,
            df_daily = df,
        )
        mapping = {
            Timeframe.DAILY:   result.daily,
            Timeframe.WEEKLY:  result.weekly,
            Timeframe.MONTHLY: result.monthly,
        }
        return mapping.get(timeframe)

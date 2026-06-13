"""
TerminalCrypto · context_modules/liquidity_monitor/monitor.py

Monitorea la liquidez global de EEUU mediante el indicador USCBBS.
(US Central Bank Balance Sheet — Balance del balance de la Fed)

Fuente: FRED API (Federal Reserve Economic Data) — gratis, sin auth básica.
URL:    https://fred.stlouisfed.org/series/WALCL

USCBBS mide:
  - Expansión cuantitativa (QE): Fed aumenta balance → más liquidez → bull
  - Contracción cuantitativa (QT): Fed reduce balance → menos liquidez → bear
  - Estado neutral: balance estable

IMPORTANTE (según PRD):
  USCBBS NO afecta el Conviction Score.
  Solo provee contexto visual al usuario.
  Se actualiza una vez al día (datos semanales de la Fed).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from enum import Enum
from typing import Optional

import httpx

logger = logging.getLogger(__name__)

# FRED API — gratis, no requiere API key para series públicas
FRED_BASE_URL  = "https://api.stlouisfed.org/fred/series/observations"
WALCL_SERIES   = "WALCL"   # Fed Balance Sheet total assets (weekly)


class LiquidityState(str, Enum):
    QE           = "quantitative_easing"    # expansión
    QT           = "quantitative_tightening"  # contracción
    NEUTRAL      = "neutral"
    UNKNOWN      = "unknown"


@dataclass
class LiquidityData:
    """Datos del balance de la Fed."""
    current_value:    float = 0.0   # en millones USD
    previous_value:   float = 0.0
    weekly_change:    float = 0.0   # cambio vs semana anterior
    monthly_change:   float = 0.0   # cambio vs mes anterior (aprox 4 semanas)
    yearly_change:    float = 0.0   # cambio vs año anterior
    state:            LiquidityState = LiquidityState.UNKNOWN
    trend_weeks:      int   = 0     # semanas consecutivas en la misma dirección
    last_updated:     str   = ""


@dataclass
class LiquidityResult:
    """Resultado completo del Liquidity Monitor."""
    data:              LiquidityData
    state:             LiquidityState
    crypto_correlation: str = ""   # impacto esperado en crypto
    interpretation:    str = ""
    # NOTA: NO incluye conviction_impact porque USCBBS no afecta el score


class LiquidityMonitor:
    """
    Obtiene el balance sheet de la Fed (WALCL) desde FRED
    y lo interpreta en términos de impacto en criptomonedas.

    Actualización: datos semanales (la Fed publica cada jueves).
    """

    def __init__(self, fred_api_key: str = "") -> None:
        # FRED permite hasta 120 requests/min sin key
        # Con key gratuita: sin límite práctico
        self._api_key = fred_api_key

    def analyze(self) -> LiquidityResult:
        """
        Obtiene y analiza el estado de liquidez global.

        Returns:
            LiquidityResult con estado, tendencia e interpretación.
        """
        data = self._fetch_fred_data()
        if data is None:
            data = self._demo_data()
            logger.warning("Usando datos demo de liquidez FRED")

        state  = self._classify_state(data)
        data.state = state
        corr   = self._crypto_correlation(state, data)
        interp = self._generate_interpretation(data, state)

        return LiquidityResult(
            data               = data,
            state              = state,
            crypto_correlation = corr,
            interpretation     = interp,
        )

    # ── Fetch FRED ───────────────────────────────

    def _fetch_fred_data(self) -> Optional[LiquidityData]:
        """Obtiene las últimas 60 semanas de WALCL desde FRED."""
        try:
            params = {
                "series_id":      WALCL_SERIES,
                "limit":          60,
                "sort_order":     "desc",
                "observation_start": "2020-01-01",
                "file_type":      "json",
            }
            if self._api_key:
                params["api_key"] = self._api_key

            with httpx.Client(timeout=20) as client:
                resp = client.get(FRED_BASE_URL, params=params)
                resp.raise_for_status()
                observations = resp.json().get("observations", [])

            if len(observations) < 5:
                return None

            # FRED devuelve desc → primera es la más reciente
            values = []
            for obs in observations:
                try:
                    values.append(float(obs["value"]))
                except (ValueError, KeyError):
                    continue

            if len(values) < 5:
                return None

            current  = values[0]
            prev_w   = values[1]                              # semana anterior
            prev_4w  = values[4] if len(values) > 4 else current   # ~1 mes
            prev_52w = values[51] if len(values) > 51 else current  # ~1 año

            # Calcular tendencia (cuántas semanas consecutivas en misma dirección)
            trend = self._count_trend_weeks(values)

            return LiquidityData(
                current_value  = current,
                previous_value = prev_w,
                weekly_change  = round(current - prev_w, 2),
                monthly_change = round(current - prev_4w, 2),
                yearly_change  = round(current - prev_52w, 2),
                trend_weeks    = trend,
                last_updated   = observations[0].get("date", ""),
            )

        except Exception as exc:
            logger.error("Error FRED API: %s", exc)
            return None

    # ── Clasificación ────────────────────────────

    @staticmethod
    def _classify_state(data: LiquidityData) -> LiquidityState:
        """
        QE:      balance subiendo sostenidamente (monthly_change > 0)
        QT:      balance bajando sostenidamente (monthly_change < 0)
        NEUTRAL: cambios mínimos
        """
        monthly = data.monthly_change
        weekly  = data.weekly_change

        # Umbral: cambio > 10B USD/semana es significativo
        threshold = 10_000  # millones

        if monthly > threshold and weekly > 0:
            return LiquidityState.QE
        if monthly < -threshold and weekly < 0:
            return LiquidityState.QT
        return LiquidityState.NEUTRAL

    @staticmethod
    def _count_trend_weeks(values: list[float]) -> int:
        """Cuenta semanas consecutivas en la misma dirección."""
        if len(values) < 2:
            return 0
        direction = 1 if values[0] > values[1] else -1
        count = 1
        for i in range(1, len(values) - 1):
            if (values[i] > values[i+1]) == (direction == 1):
                count += 1
            else:
                break
        return count

    @staticmethod
    def _crypto_correlation(state: LiquidityState, data: LiquidityData) -> str:
        """Describe la correlación histórica con crypto."""
        if state == LiquidityState.QE:
            return (
                "POSITIVA — Históricamente, expansión del balance de la Fed "
                "correlaciona con bull markets en crypto (2020-2021)."
            )
        if state == LiquidityState.QT:
            return (
                "NEGATIVA — Contracción del balance correlaciona con "
                "bear markets en crypto (2022)."
            )
        return "NEUTRAL — Sin tendencia clara de liquidez."

    @staticmethod
    def _generate_interpretation(
        data: LiquidityData, state: LiquidityState
    ) -> str:
        val_t = data.current_value / 1_000_000   # convertir a billones
        if state == LiquidityState.QE:
            return (
                f"EXPANSION DE LIQUIDEZ. Fed Balance: ${val_t:.2f}T. "
                f"Creciendo {data.trend_weeks} semanas consecutivas. "
                "Contexto macroeconomico favorable para activos de riesgo."
            )
        if state == LiquidityState.QT:
            return (
                f"CONTRACCION DE LIQUIDEZ. Fed Balance: ${val_t:.2f}T. "
                f"Reduciendose {data.trend_weeks} semanas consecutivas. "
                "Presion macroeconomica sobre activos de riesgo."
            )
        return (
            f"LIQUIDEZ ESTABLE. Fed Balance: ${val_t:.2f}T. "
            "Sin cambios significativos en la politica monetaria."
        )

    @staticmethod
    def _demo_data() -> LiquidityData:
        """Datos demo para desarrollo."""
        return LiquidityData(
            current_value  = 7_200_000,   # 7.2T USD en millones
            previous_value = 7_190_000,
            weekly_change  = 10_000,
            monthly_change = 35_000,
            yearly_change  = -500_000,
            state          = LiquidityState.QE,
            trend_weeks    = 4,
            last_updated   = "2024-01-11",
        )

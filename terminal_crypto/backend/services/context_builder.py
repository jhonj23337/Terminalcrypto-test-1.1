"""
TerminalCrypto · backend/services/context_builder.py

Construye el MarketContext completo combinando los 4 modulos de Fase 4:
  - NarrativeScanner
  - SmartMoneyTracker
  - MarketPhaseEngine
  - LiquidityMonitor (contexto visual, no afecta score)

El MarketContext resultante alimenta el ConvictionScoreEngine.
"""

from __future__ import annotations

import logging
from typing import Optional

from analysis_engine.conviction_score.engine import MarketContext
from context_modules.narrative_scanner       import NarrativeScanner
from context_modules.smart_money_tracker     import SmartMoneyTracker
from context_modules.market_phase_engine     import MarketPhaseEngine
from context_modules.liquidity_monitor       import LiquidityMonitor

logger = logging.getLogger(__name__)


class ContextBuilder:
    """
    Orquesta todos los modulos de contexto y construye
    un MarketContext listo para el ConvictionScoreEngine.
    """

    def __init__(
        self,
        cmc_api_key:  str = "",
        binance_key:  str = "",
        binance_sec:  str = "",
        fred_api_key: str = "",
    ) -> None:
        self._narrative  = NarrativeScanner()
        self._smart      = SmartMoneyTracker(binance_key, binance_sec)
        self._phase      = MarketPhaseEngine(cmc_api_key)
        self._liquidity  = LiquidityMonitor(fred_api_key)

        # Cache del contexto global (se actualiza cada 30 min)
        self._global_phase    = None
        self._global_liquidity = None

    def build_global_context(self) -> dict:
        """
        Obtiene el contexto de mercado global (dominancias, liquidez).
        Se debe llamar antes del ciclo de escaneo.
        Cacheable — no cambia vela a vela.
        """
        logger.info("Actualizando contexto global de mercado...")
        try:
            self._global_phase    = self._phase.analyze()
            logger.info("Fase de mercado: %s", self._global_phase.phase.value)
        except Exception as exc:
            logger.error("Error en MarketPhaseEngine: %s", exc)

        try:
            self._global_liquidity = self._liquidity.analyze()
            logger.info("Liquidez: %s", self._global_liquidity.state.value)
        except Exception as exc:
            logger.error("Error en LiquidityMonitor: %s", exc)

        return {
            "phase":     self._global_phase,
            "liquidity": self._global_liquidity,
        }

    def build_for_symbol(self, symbol: str) -> MarketContext:
        """
        Construye MarketContext especifico para un simbolo.
        Combina contexto global + datos especificos del activo.

        Args:
            symbol: Ticker del activo (ej: "SOL", "ARB")

        Returns:
            MarketContext listo para ConvictionScoreEngine.
        """
        ctx = MarketContext()

        # ── Dominancias (contexto global) ─────────
        if self._global_phase:
            d = self._global_phase.dominance
            ctx.btc_dominance   = d.btc_dominance
            ctx.eth_dominance   = d.eth_dominance
            ctx.others_btc      = self._global_phase.othersbtc
            ctx.altseason_index = d.altseason_index

        # ── Narrativa del activo ───────────────────
        try:
            narr = self._narrative.classify(symbol)
            ctx.narrative_score = narr.narrative_score
        except Exception as exc:
            logger.debug("Error narrativa %s: %s", symbol, exc)

        # ── Smart Money (OI + Funding Rate + Vol) ──
        try:
            sm = self._smart.analyze(symbol)
            ctx.open_interest_usd  = sm.open_interest_usd
            ctx.funding_rate       = sm.funding_rate
            ctx.volume_change_pct  = sm.volume_change_pct
        except Exception as exc:
            logger.debug("Error smart money %s: %s", symbol, exc)

        return ctx

    def get_phase_summary(self) -> str:
        """Resumen textual del estado del mercado para el dashboard."""
        if not self._global_phase:
            return "Contexto de mercado no disponible"

        p = self._global_phase
        lines = [
            f"Fase: {p.phase.value}",
            f"Flujo: {p.capital_flow.value}",
            *p.context_notes[:4],
        ]
        if p.altseason_active:
            lines.append("ALTSEASON ACTIVA")

        return " | ".join(lines)

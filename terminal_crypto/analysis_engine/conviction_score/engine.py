"""
TerminalCrypto · analysis_engine/conviction_score/engine.py

Conviction Score Engine.
Toma el resultado del VMC Core Engine y lo enriquece con contexto de mercado.

Pesos definidos en el PRD:
  Señales VMC          → peso principal  (ya viene calculado del VMC Engine, max 75)
  Divergencias         → +10 confirmadas
  Volumen / Liquidez   → hasta +5
  Open Interest        → hasta +5
  Funding Rate         → hasta +5
  Momentum multitemp.  → ya incluido en jerarquía
  Dominancias          → hasta +5
  Narrative Scanner    → hasta +5

Total máximo: 100.0
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional

from analysis_engine.vmc_core_engine.models import (
    MultiTimeframeResult,
    SignalHierarchy,
    DivergenceType,
    SignalType,
)

logger = logging.getLogger(__name__)


@dataclass
class MarketContext:
    """
    Contexto de mercado externo al VMC.
    Alimentado por Market Phase Engine, Dominance Monitor, etc.
    Todos los valores son opcionales: si no están disponibles
    el score se calcula con lo que haya.
    """
    btc_dominance:    Optional[float] = None   # %
    eth_dominance:    Optional[float] = None   # %
    others_btc:       Optional[float] = None   # % altcoins vs BTC
    altseason_index:  Optional[float] = None   # 0-100
    volume_24h_usd:   Optional[float] = None   # volumen en USD
    volume_change_pct: Optional[float] = None  # cambio % vs día anterior
    open_interest_usd: Optional[float] = None  # OI en futuros
    funding_rate:     Optional[float] = None   # tasa de financiamiento
    narrative_score:  Optional[float] = None   # 0-10 del Narrative Scanner


@dataclass
class ConvictionScoreResult:
    """Resultado final del Conviction Score Engine."""
    symbol:           str
    final_score:      float          # 0.0 – 100.0
    vmc_base:         float          # aporte del VMC (ya calculado)
    divergence_bonus: float          # aporte de divergencias
    volume_bonus:     float          # aporte de volumen
    oi_bonus:         float          # aporte de OI
    funding_bonus:    float          # aporte de funding rate
    dominance_bonus:  float          # aporte de dominancias
    narrative_bonus:  float          # aporte de narrativas
    breakdown:        dict[str, float] = None  # desglose completo

    def __post_init__(self):
        if self.breakdown is None:
            self.breakdown = {
                "vmc_base":         self.vmc_base,
                "divergence_bonus": self.divergence_bonus,
                "volume_bonus":     self.volume_bonus,
                "oi_bonus":         self.oi_bonus,
                "funding_bonus":    self.funding_bonus,
                "dominance_bonus":  self.dominance_bonus,
                "narrative_bonus":  self.narrative_bonus,
            }


class ConvictionScoreEngine:
    """
    Calcula el Conviction Score final combinando:
      1. Score base del VMC Core Engine (max 75)
      2. Bonificaciones de contexto de mercado (max 25)
    
    USBCOI y USCBBS NO afectan el score (definido en PRD).
    Solo proveen contexto visual al usuario.
    """

    def calculate(
        self,
        mtf_result: MultiTimeframeResult,
        context:    Optional[MarketContext] = None,
    ) -> ConvictionScoreResult:
        """
        Calcula el score final para una señal detectada.

        Args:
            mtf_result: Resultado del MultiTimeframeAnalyzer
            context:    Contexto de mercado (opcional)

        Returns:
            ConvictionScoreResult con score 0–100 y desglose.
        """
        if context is None:
            context = MarketContext()

        # Base VMC (ya calculada por el MultiTimeframeAnalyzer, max 75)
        vmc_base = min(mtf_result.conviction, 75.0)

        # Bonificaciones de contexto (max 25 en total)
        div_bonus  = self._divergence_bonus(mtf_result)
        vol_bonus  = self._volume_bonus(context)
        oi_bonus   = self._open_interest_bonus(context)
        fund_bonus = self._funding_rate_bonus(context, mtf_result)
        dom_bonus  = self._dominance_bonus(context, mtf_result)
        narr_bonus = self._narrative_bonus(context)

        total_bonus = div_bonus + vol_bonus + oi_bonus + fund_bonus + dom_bonus + narr_bonus
        total_bonus = min(total_bonus, 25.0)  # cap en 25

        final = round(min(vmc_base + total_bonus, 100.0), 2)

        return ConvictionScoreResult(
            symbol           = mtf_result.symbol,
            final_score      = final,
            vmc_base         = vmc_base,
            divergence_bonus = div_bonus,
            volume_bonus     = vol_bonus,
            oi_bonus         = oi_bonus,
            funding_bonus    = fund_bonus,
            dominance_bonus  = dom_bonus,
            narrative_bonus  = narr_bonus,
        )

    # ── Bonificaciones ───────────────────────────

    def _divergence_bonus(self, mtf: MultiTimeframeResult) -> float:
        """
        Divergencias confirmadas agregan conviction.
        Hidden divergences tienen peso ligeramente menor
        porque son de continuación, no de reversión.
        """
        bonus = 0.0
        signals = [s for s in [mtf.daily, mtf.weekly, mtf.monthly] if s]

        for sig in signals:
            if sig.divergence == DivergenceType.BULLISH:
                bonus += 5.0
            elif sig.divergence == DivergenceType.BEARISH:
                bonus += 5.0
            elif sig.divergence in (DivergenceType.HIDDEN_BULLISH,
                                    DivergenceType.HIDDEN_BEARISH):
                bonus += 3.0

        return min(bonus, 10.0)

    def _volume_bonus(self, ctx: MarketContext) -> float:
        """
        Volumen elevado con respecto al día anterior confirma la señal.
        """
        if ctx.volume_change_pct is None:
            return 0.0
        if ctx.volume_change_pct >= 100:
            return 5.0
        if ctx.volume_change_pct >= 50:
            return 3.0
        if ctx.volume_change_pct >= 20:
            return 1.5
        if ctx.volume_change_pct < 0:
            return -1.0  # volumen cayendo penaliza
        return 0.0

    def _open_interest_bonus(self, ctx: MarketContext) -> float:
        """
        OI creciente con precio subiendo = confirmación alcista.
        OI decreciente con precio bajando = confirmación bajista.
        """
        if ctx.open_interest_usd is None:
            return 0.0
        # Simplificado: OI alto en términos absolutos suma
        # En producción se compara contra media histórica del activo
        if ctx.open_interest_usd > 500_000_000:   # > 500M USD
            return 5.0
        if ctx.open_interest_usd > 100_000_000:   # > 100M USD
            return 3.0
        if ctx.open_interest_usd > 10_000_000:    # > 10M USD
            return 1.0
        return 0.0

    def _funding_rate_bonus(
        self,
        ctx: MarketContext,
        mtf: MultiTimeframeResult,
    ) -> float:
        """
        Funding rate negativo en señal BUY = mercado bajista sobreextendido
        → excelente condición para compra (squeeze potencial).
        Funding rate positivo en señal SELL = mercado alcista sobreextendido.
        """
        if ctx.funding_rate is None:
            return 0.0

        signal_type = None
        if mtf.daily:
            signal_type = mtf.daily.signal_type

        if signal_type == SignalType.BUY:
            if ctx.funding_rate < -0.01:   # muy negativo → squeeze bajista
                return 5.0
            if ctx.funding_rate < 0:
                return 2.0
        elif signal_type == SignalType.SELL:
            if ctx.funding_rate > 0.01:    # muy positivo → sobreextendido
                return 5.0
            if ctx.funding_rate > 0:
                return 2.0

        return 0.0

    def _dominance_bonus(
        self,
        ctx: MarketContext,
        mtf: MultiTimeframeResult,
    ) -> float:
        """
        BTC dominance bajando + señal en altcoin = contexto favorable.
        OTHERSBTC subiendo = capital rotando hacia altcoins.
        """
        bonus = 0.0

        if ctx.btc_dominance is not None:
            # BTC.D bajando favorece altcoins (señal BUY en altcoin)
            if ctx.btc_dominance < 40 and mtf.daily:
                if mtf.daily.signal_type == SignalType.BUY:
                    bonus += 2.0
            elif ctx.btc_dominance > 60 and mtf.daily:
                if mtf.daily.signal_type == SignalType.BUY:
                    bonus -= 1.0  # BTC dominante penaliza altcoins

        if ctx.altseason_index is not None:
            if ctx.altseason_index >= 75:
                bonus += 3.0   # altseason plena
            elif ctx.altseason_index >= 50:
                bonus += 1.5

        return min(max(bonus, 0.0), 5.0)

    def _narrative_bonus(self, ctx: MarketContext) -> float:
        """
        Activos dentro de narrativas activas tienen mayor probabilidad
        de continuación. Score 0-10 provisto por Narrative Scanner.
        """
        if ctx.narrative_score is None:
            return 0.0
        # Escala lineal: score 10 → bonus 5, score 5 → bonus 2.5
        return min((ctx.narrative_score / 10.0) * 5.0, 5.0)

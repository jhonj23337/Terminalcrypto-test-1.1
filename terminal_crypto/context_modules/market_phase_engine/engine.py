"""
TerminalCrypto · context_modules/market_phase_engine/engine.py

Analiza el contexto macro del mercado crypto mediante:
  - BTC.D   (Bitcoin Dominance)
  - ETH.D   (Ethereum Dominance)
  - USDT.D  (Stablecoin Dominance — mide miedo/codicia)
  - USDC.D  (Stablecoin Dominance complementario)
  - OTHERS.D / OTHERSBTC (capital en altcoins vs BTC)
  - Altcoin Season Index

Fuente: CoinMarketCap Global Metrics API (gratis).
Todos estos datos son públicos y no requieren scraping de TradingView.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

import httpx

logger = logging.getLogger(__name__)

CMC_GLOBAL_URL = "https://pro-api.coinmarketcap.com/v1/global-metrics/quotes/latest"


class MarketPhase(str, Enum):
    """Fase actual del mercado crypto."""
    ALTSEASON       = "altseason"        # capital rotando a altcoins masivamente
    EARLY_ALTSEASON = "early_altseason"  # inicio de rotación
    BTC_SEASON      = "btc_season"       # capital concentrado en BTC
    TRANSITION      = "transition"       # fase indeterminada
    STABLECOIN_FLEE = "stablecoin_flee"  # capital huyendo a stables (miedo)


class CapitalFlow(str, Enum):
    """Dirección del flujo de capital."""
    INTO_BTC        = "into_btc"
    INTO_ETH        = "into_eth"
    INTO_ALTCOINS   = "into_altcoins"
    INTO_STABLES    = "into_stables"
    NEUTRAL         = "neutral"


@dataclass
class DominanceData:
    """Datos de dominancia de mercado."""
    btc_dominance:      float = 0.0
    eth_dominance:      float = 0.0
    usdt_dominance:     float = 0.0
    usdc_dominance:     float = 0.0
    others_dominance:   float = 0.0   # OTHERS.D
    total_market_cap:   float = 0.0
    altcoin_market_cap: float = 0.0
    altseason_index:    float = 0.0   # 0-100


@dataclass
class MarketPhaseResult:
    """Resultado completo del análisis de fase de mercado."""
    dominance:          DominanceData
    phase:              MarketPhase
    capital_flow:       CapitalFlow
    othersbtc:          float = 0.0   # ratio altcoin mcap / BTC mcap
    altseason_active:   bool  = False
    context_notes:      list[str] = field(default_factory=list)
    ai_interpretation:  str  = ""

    @property
    def is_favorable_for_altcoins(self) -> bool:
        """True si el contexto favorece compras en altcoins."""
        return self.phase in (
            MarketPhase.ALTSEASON,
            MarketPhase.EARLY_ALTSEASON,
        ) or self.capital_flow == CapitalFlow.INTO_ALTCOINS


class MarketPhaseEngine:
    """
    Analiza la fase del mercado usando dominancias de CoinMarketCap.
    Clasifica el contexto y determina si es favorable para altcoins.
    """

    def __init__(self, cmc_api_key: str = "") -> None:
        self._api_key = cmc_api_key

    def analyze(self) -> MarketPhaseResult:
        """
        Obtiene datos de dominancia y determina la fase actual del mercado.

        Returns:
            MarketPhaseResult con fase, flujo de capital y contexto.
        """
        dominance = self._fetch_dominance()
        if dominance is None:
            dominance = self._demo_dominance()
            logger.warning("Usando datos demo de dominancia")

        othersbtc = self._calculate_othersbtc(dominance)
        phase     = self._classify_phase(dominance)
        flow      = self._classify_capital_flow(dominance)
        notes     = self._build_notes(dominance, phase, flow)
        interp    = self._generate_interpretation(dominance, phase, flow)

        return MarketPhaseResult(
            dominance        = dominance,
            phase            = phase,
            capital_flow     = flow,
            othersbtc        = othersbtc,
            altseason_active = dominance.altseason_index >= 75,
            context_notes    = notes,
            ai_interpretation= interp,
        )

    # ── Fetch de datos ───────────────────────────

    def _fetch_dominance(self) -> Optional[DominanceData]:
        if not self._api_key:
            return None
        try:
            with httpx.Client(timeout=15) as client:
                resp = client.get(
                    CMC_GLOBAL_URL,
                    headers={"X-CMC_PRO_API_KEY": self._api_key},
                    params={"convert": "USD"},
                )
                resp.raise_for_status()
                data = resp.json().get("data", {})
                quote = data.get("quote", {}).get("USD", {})

                btc_d  = float(data.get("btc_dominance", 0))
                eth_d  = float(data.get("eth_dominance", 0))
                total  = float(quote.get("total_market_cap", 0))
                others = round(100.0 - btc_d - eth_d, 2)

                # Altseason Index: si >75% de top100 supera BTC en 90d = altseason
                # Aproximación simple basada en dominancia
                altseason_idx = self._estimate_altseason_index(btc_d, others)

                return DominanceData(
                    btc_dominance    = btc_d,
                    eth_dominance    = eth_d,
                    usdt_dominance   = float(data.get("stablecoin_volume_24h_reported_percentage_of_total_volume", 5)),
                    usdc_dominance   = 0.0,
                    others_dominance = others,
                    total_market_cap = total,
                    altcoin_market_cap = total * (others / 100),
                    altseason_index  = altseason_idx,
                )
        except Exception as exc:
            logger.error("Error fetching dominance: %s", exc)
            return None

    # ── Clasificación de fase ────────────────────

    def _classify_phase(self, d: DominanceData) -> MarketPhase:
        """
        Reglas de clasificación de fase basadas en dominancias.

        Altseason:       BTC.D < 40% Y OTHERS.D > 50%
        Early Altseason: BTC.D < 45% Y OTHERS.D > 45%
        BTC Season:      BTC.D > 55%
        Stablecoin Flee: USDT.D + USDC.D > 15% (miedo extremo)
        Transition:      resto
        """
        stable_total = d.usdt_dominance + d.usdc_dominance

        if stable_total > 15:
            return MarketPhase.STABLECOIN_FLEE

        if d.btc_dominance < 40 and d.others_dominance > 50:
            return MarketPhase.ALTSEASON

        if d.btc_dominance < 45 and d.others_dominance > 45:
            return MarketPhase.EARLY_ALTSEASON

        if d.btc_dominance > 55:
            return MarketPhase.BTC_SEASON

        return MarketPhase.TRANSITION

    def _classify_capital_flow(self, d: DominanceData) -> CapitalFlow:
        """Determina hacia dónde fluye el capital."""
        if d.btc_dominance > 52:
            return CapitalFlow.INTO_BTC
        if d.eth_dominance > 20:
            return CapitalFlow.INTO_ETH
        if d.others_dominance > 50:
            return CapitalFlow.INTO_ALTCOINS
        if d.usdt_dominance > 10:
            return CapitalFlow.INTO_STABLES
        return CapitalFlow.NEUTRAL

    # ── OTHERSBTC ────────────────────────────────

    @staticmethod
    def _calculate_othersbtc(d: DominanceData) -> float:
        """
        OTHERSBTC = capitalización altcoins / capitalización BTC.
        Ratio > 1.0 = altcoins valen más que BTC en conjunto.
        """
        if d.btc_dominance == 0:
            return 0.0
        btc_mcap    = d.total_market_cap * (d.btc_dominance / 100)
        others_mcap = d.total_market_cap * (d.others_dominance / 100)
        if btc_mcap == 0:
            return 0.0
        return round(others_mcap / btc_mcap, 4)

    @staticmethod
    def _estimate_altseason_index(btc_d: float, others_d: float) -> float:
        """
        Aproximación del Altseason Index (0-100).
        100 = altseason plena, 0 = BTC season total.
        """
        # Si BTC.D baja, altseason sube linealmente
        btc_score    = max(0, (60 - btc_d) / 60 * 100)
        others_score = min(100, others_d * 2)
        return round((btc_score * 0.6 + others_score * 0.4), 2)

    # ── Notas e interpretación ───────────────────

    @staticmethod
    def _build_notes(
        d: DominanceData,
        phase: MarketPhase,
        flow: CapitalFlow,
    ) -> list[str]:
        notes = [
            f"BTC.D: {d.btc_dominance:.1f}%",
            f"ETH.D: {d.eth_dominance:.1f}%",
            f"OTHERS.D: {d.others_dominance:.1f}%",
            f"Altseason Index: {d.altseason_index:.0f}/100",
            f"Fase: {phase.value}",
            f"Flujo: {flow.value}",
        ]
        return notes

    @staticmethod
    def _generate_interpretation(
        d: DominanceData,
        phase: MarketPhase,
        flow: CapitalFlow,
    ) -> str:
        """Interpretación automática del contexto de mercado."""
        if phase == MarketPhase.ALTSEASON:
            return (
                f"ALTSEASON ACTIVA. BTC.D en {d.btc_dominance:.1f}% — "
                "el capital está rotando masivamente hacia altcoins. "
                "Contexto altamente favorable para señales de compra en altcoins."
            )
        if phase == MarketPhase.EARLY_ALTSEASON:
            return (
                f"INICIO DE ALTSEASON. BTC.D en {d.btc_dominance:.1f}% — "
                "rotación de capital comenzando. "
                "Señales A+ y A en altcoins con alta probabilidad de éxito."
            )
        if phase == MarketPhase.BTC_SEASON:
            return (
                f"BTC SEASON. Dominancia BTC en {d.btc_dominance:.1f}% — "
                "el capital se concentra en Bitcoin. "
                "Altcoins en desventaja. Priorizar señales en BTC/ETH."
            )
        if phase == MarketPhase.STABLECOIN_FLEE:
            return (
                "MIEDO EN EL MERCADO. Capital huyendo hacia stablecoins. "
                "Señales de compra deben tratarse con mayor precaución."
            )
        return (
            f"MERCADO EN TRANSICION. BTC.D: {d.btc_dominance:.1f}%, "
            f"OTHERS.D: {d.others_dominance:.1f}%. "
            "Sin fase definida — monitorear dominancias."
        )

    @staticmethod
    def _demo_dominance() -> DominanceData:
        """Datos demo para desarrollo sin API key."""
        return DominanceData(
            btc_dominance    = 52.5,
            eth_dominance    = 16.8,
            usdt_dominance   = 5.2,
            usdc_dominance   = 2.1,
            others_dominance = 23.4,
            total_market_cap = 2_400_000_000_000,
            altcoin_market_cap = 562_000_000_000,
            altseason_index  = 38.0,
        )

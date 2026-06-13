"""
TerminalCrypto · context_modules/narrative_scanner/scanner.py

Clasifica activos dentro de narrativas activas del mercado crypto.

Narrativas actuales del mercado (actualizables sin tocar el motor):
  - Layer 1 / Layer 2
  - DeFi (DEX, Lending, Yield)
  - AI & Big Data
  - RWA (Real World Assets)
  - Gaming & Metaverse
  - Meme Coins
  - BTC Ecosystem (Ordinals, Runes)
  - Liquid Staking
  - Privacy
  - Infrastructure / Interoperability

El score de narrativa (0-10) alimenta el Conviction Score Engine.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

logger = logging.getLogger(__name__)


class Narrative(str, Enum):
    LAYER_1           = "Layer 1"
    LAYER_2           = "Layer 2"
    DEFI              = "DeFi"
    AI_BIG_DATA       = "AI & Big Data"
    RWA               = "RWA"
    GAMING_METAVERSE  = "Gaming & Metaverse"
    MEME              = "Meme Coins"
    BTC_ECOSYSTEM     = "BTC Ecosystem"
    LIQUID_STAKING    = "Liquid Staking"
    PRIVACY           = "Privacy"
    INFRASTRUCTURE    = "Infrastructure"
    UNKNOWN           = "Unknown"


@dataclass
class NarrativeResult:
    symbol:          str
    narrative:       Narrative
    narrative_score: float        # 0.0 – 10.0 (fuerza de la narrativa)
    is_trending:     bool = False
    notes:           str  = ""


class NarrativeScanner:
    """
    Clasifica un activo en su narrativa y calcula qué tan
    activa/trending está esa narrativa en el mercado actual.

    La base de datos de narrativas es un dict actualizable.
    En producción se puede extender con feeds de noticias + NLP.
    """

    # ── Base de datos de narrativas ──────────────
    # Formato: symbol -> (Narrative, base_score)
    # base_score: fuerza estructural de la narrativa (0-10)
    # trending bonus se agrega dinámicamente

    NARRATIVE_DB: dict[str, tuple[Narrative, float]] = {
        # Layer 1
        "ETH":   (Narrative.LAYER_1, 9.0),
        "SOL":   (Narrative.LAYER_1, 8.5),
        "ADA":   (Narrative.LAYER_1, 6.0),
        "AVAX":  (Narrative.LAYER_1, 7.5),
        "SUI":   (Narrative.LAYER_1, 8.0),
        "APT":   (Narrative.LAYER_1, 7.0),
        "TON":   (Narrative.LAYER_1, 7.5),
        "SEI":   (Narrative.LAYER_1, 7.0),
        "INJ":   (Narrative.LAYER_1, 7.5),
        "NEAR":  (Narrative.LAYER_1, 6.5),

        # Layer 2
        "MATIC": (Narrative.LAYER_2, 7.0),
        "ARB":   (Narrative.LAYER_2, 8.0),
        "OP":    (Narrative.LAYER_2, 8.0),
        "IMX":   (Narrative.LAYER_2, 6.5),
        "STRK":  (Narrative.LAYER_2, 7.0),
        "MANTA": (Narrative.LAYER_2, 6.0),
        "BLAST": (Narrative.LAYER_2, 6.5),
        "ZKSYNC":(Narrative.LAYER_2, 7.0),
        "SCROLL":(Narrative.LAYER_2, 6.5),

        # DeFi
        "UNI":   (Narrative.DEFI, 8.0),
        "AAVE":  (Narrative.DEFI, 8.5),
        "CRV":   (Narrative.DEFI, 6.5),
        "MKR":   (Narrative.DEFI, 7.5),
        "SNX":   (Narrative.DEFI, 6.0),
        "COMP":  (Narrative.DEFI, 6.0),
        "GMX":   (Narrative.DEFI, 7.5),
        "DYDX":  (Narrative.DEFI, 7.0),
        "JUP":   (Narrative.DEFI, 7.5),
        "ONDO":  (Narrative.DEFI, 7.0),

        # AI & Big Data
        "FET":   (Narrative.AI_BIG_DATA, 8.5),
        "AGIX":  (Narrative.AI_BIG_DATA, 7.5),
        "OCEAN": (Narrative.AI_BIG_DATA, 7.0),
        "TAO":   (Narrative.AI_BIG_DATA, 9.0),
        "RNDR":  (Narrative.AI_BIG_DATA, 8.5),
        "WLD":   (Narrative.AI_BIG_DATA, 7.5),
        "GRT":   (Narrative.AI_BIG_DATA, 7.0),
        "ALT":   (Narrative.AI_BIG_DATA, 7.0),
        "ARKM":  (Narrative.AI_BIG_DATA, 7.5),
        "AKT":   (Narrative.AI_BIG_DATA, 7.5),

        # RWA
        "LINK":  (Narrative.RWA, 8.5),
        "MKR":   (Narrative.RWA, 7.5),
        "ONDO":  (Narrative.RWA, 8.0),
        "POLYX": (Narrative.RWA, 7.0),
        "CFG":   (Narrative.RWA, 6.5),

        # Gaming & Metaverse
        "AXS":   (Narrative.GAMING_METAVERSE, 6.0),
        "SAND":  (Narrative.GAMING_METAVERSE, 5.5),
        "MANA":  (Narrative.GAMING_METAVERSE, 5.5),
        "BEAM":  (Narrative.GAMING_METAVERSE, 7.0),
        "RONIN": (Narrative.GAMING_METAVERSE, 7.0),
        "GALA":  (Narrative.GAMING_METAVERSE, 5.5),
        "ILV":   (Narrative.GAMING_METAVERSE, 6.0),

        # Meme Coins
        "DOGE":  (Narrative.MEME, 8.0),
        "SHIB":  (Narrative.MEME, 7.5),
        "PEPE":  (Narrative.MEME, 7.5),
        "FLOKI": (Narrative.MEME, 6.5),
        "BONK":  (Narrative.MEME, 7.0),
        "WIF":   (Narrative.MEME, 7.5),
        "POPCAT":(Narrative.MEME, 7.0),
        "MOG":   (Narrative.MEME, 6.5),

        # BTC Ecosystem
        "ORDI":  (Narrative.BTC_ECOSYSTEM, 8.0),
        "SATS":  (Narrative.BTC_ECOSYSTEM, 7.0),
        "RUNE":  (Narrative.BTC_ECOSYSTEM, 8.0),
        "STX":   (Narrative.BTC_ECOSYSTEM, 7.5),
        "CORE":  (Narrative.BTC_ECOSYSTEM, 7.0),

        # Liquid Staking
        "LDO":   (Narrative.LIQUID_STAKING, 8.0),
        "RPL":   (Narrative.LIQUID_STAKING, 7.0),
        "SFRXETH":(Narrative.LIQUID_STAKING, 6.5),
        "ANKR":  (Narrative.LIQUID_STAKING, 6.0),
        "SSV":   (Narrative.LIQUID_STAKING, 6.5),

        # Privacy
        "XMR":   (Narrative.PRIVACY, 7.5),
        "ZEC":   (Narrative.PRIVACY, 6.5),
        "SCRT":  (Narrative.PRIVACY, 6.0),
        "ROSE":  (Narrative.PRIVACY, 7.0),
        "NYM":   (Narrative.PRIVACY, 6.0),

        # Infrastructure
        "DOT":   (Narrative.INFRASTRUCTURE, 7.0),
        "ATOM":  (Narrative.INFRASTRUCTURE, 7.0),
        "OSMO":  (Narrative.INFRASTRUCTURE, 6.5),
        "AR":    (Narrative.INFRASTRUCTURE, 7.5),
        "FIL":   (Narrative.INFRASTRUCTURE, 6.5),
        "HNT":   (Narrative.INFRASTRUCTURE, 6.5),
        "IO":    (Narrative.INFRASTRUCTURE, 7.0),
        "IOTX":  (Narrative.INFRASTRUCTURE, 6.0),
    }

    # Narrativas actualmente trending (actualizar según ciclo del mercado)
    # En producción se actualiza desde feeds de noticias + volumen on-chain
    TRENDING_NARRATIVES: set[Narrative] = {
        Narrative.AI_BIG_DATA,
        Narrative.BTC_ECOSYSTEM,
        Narrative.LAYER_1,
        Narrative.RWA,
    }

    def classify(self, symbol: str) -> NarrativeResult:
        """
        Clasifica un activo en su narrativa y calcula el score.

        Args:
            symbol: Ticker del activo (ej: "SOL", "TAO", "ARB")

        Returns:
            NarrativeResult con narrativa y score 0–10.
        """
        symbol = symbol.upper().strip()
        entry  = self.NARRATIVE_DB.get(symbol)

        if entry is None:
            return NarrativeResult(
                symbol          = symbol,
                narrative       = Narrative.UNKNOWN,
                narrative_score = 0.0,
                is_trending     = False,
                notes           = "Activo no clasificado",
            )

        narrative, base_score = entry
        is_trending           = narrative in self.TRENDING_NARRATIVES

        # Bonus por narrativa trending
        trending_bonus = 1.5 if is_trending else 0.0
        final_score    = round(min(base_score + trending_bonus, 10.0), 2)

        return NarrativeResult(
            symbol          = symbol,
            narrative       = narrative,
            narrative_score = final_score,
            is_trending     = is_trending,
            notes           = f"Trending: {'Si' if is_trending else 'No'}",
        )

    def classify_batch(self, symbols: list[str]) -> dict[str, NarrativeResult]:
        """Clasifica múltiples activos en una sola llamada."""
        return {s: self.classify(s) for s in symbols}

    def get_trending_assets(self) -> list[str]:
        """Devuelve todos los símbolos que pertenecen a narrativas trending."""
        return [
            sym for sym, (narr, _) in self.NARRATIVE_DB.items()
            if narr in self.TRENDING_NARRATIVES
        ]

    def get_by_narrative(self, narrative: Narrative) -> list[str]:
        """Devuelve todos los símbolos de una narrativa específica."""
        return [
            sym for sym, (narr, _) in self.NARRATIVE_DB.items()
            if narr == narrative
        ]

    def update_trending(self, narratives: set[Narrative]) -> None:
        """
        Actualiza las narrativas trending.
        Llamar desde el scheduler cuando cambia el ciclo de mercado.
        """
        self.TRENDING_NARRATIVES = narratives
        logger.info("Narrativas trending actualizadas: %s",
                    [n.value for n in narratives])

"""
TerminalCrypto · backend/services/cmc_provider.py
Obtiene el ranking top 1000 de CoinMarketCap.
Devuelve la lista de símbolos ordenada por rank para el scanner.
"""

from __future__ import annotations

import logging
import time
from typing import Optional
from dataclasses import dataclass

import httpx

logger = logging.getLogger(__name__)

CMC_BASE_URL = "https://pro-api.coinmarketcap.com/v1"

@dataclass
class CryptoAsset:
    rank:       int
    symbol:     str
    name:       str
    market_cap: float
    price:      float
    slug:       str

class CoinMarketCapProvider:
    """
    Obtiene el top 1000 de CoinMarketCap y lo divide en:
      - top_200:    posiciones 1–200   (mercado principal)
      - emerging:   posiciones 201–500 (expansión)
      - high_opp:   posiciones 501–1000 (alta oportunidad)
    """

    def __init__(self, api_key: str = "") -> None:
        self._api_key  = api_key
        self._cache:    Optional[list[CryptoAsset]] = None
        self._cache_ts: float = 0.0
        self._cache_ttl = 900  # 15 minutos

    def get_top_1000(self) -> list[CryptoAsset]:
        if self._cache and (time.time() - self._cache_ts) < self._cache_ttl:
            return self._cache

        assets = self._fetch_top_1000()
        if assets:
            self._cache    = assets
            self._cache_ts = time.time()
        return assets or []

    def get_top_200(self) -> list[CryptoAsset]:
        return [a for a in self.get_top_1000() if a.rank <= 200]

    def get_emerging(self) -> list[CryptoAsset]:
        return [a for a in self.get_top_1000() if 200 < a.rank <= 500]

    def get_high_opportunity(self) -> list[CryptoAsset]:
        return [a for a in self.get_top_1000() if 500 < a.rank <= 1000]

    def get_symbols_top_200(self) -> list[str]:
        return [a.symbol for a in self.get_top_200()]

    def get_symbols_emerging(self) -> list[str]:
        return [a.symbol for a in self.get_emerging()]

    def _fetch_top_1000(self) -> Optional[list[CryptoAsset]]:
        if not self._api_key:
            logger.warning("CMC API key no configurada — usando lista demo")
            return self._demo_list()

        headers = {"X-CMC_PRO_API_KEY": self._api_key, "Accept": "application/json"}
        assets: list[CryptoAsset] = []

        # CMC devuelve máximo 5000 por request; pedimos 1000 en 2 bloques
        for start in [1, 501]:
            try:
                with httpx.Client(timeout=30) as client:
                    resp = client.get(
                        f"{CMC_BASE_URL}/cryptocurrency/listings/latest",
                        headers=headers,
                        params={"start": start, "limit": 500, "convert": "USD"},
                    )
                    resp.raise_for_status()
                    data = resp.json().get("data", [])
                    for item in data:
                        assets.append(CryptoAsset(
                            rank       = item["cmc_rank"],
                            symbol     = item["symbol"],
                            name       = item["name"],
                            slug       = item["slug"],
                            market_cap = item["quote"]["USD"].get("market_cap", 0) or 0,
                            price      = item["quote"]["USD"].get("price", 0) or 0,
                        ))
            except Exception as exc:
                logger.error("Error CMC (start=%d): %s", start, exc)

        return sorted(assets, key=lambda a: a.rank) if assets else None

    @staticmethod
    def _demo_list() -> list[CryptoAsset]:
        """Lista mínima para desarrollo sin API key."""
        demo = [
            ("BTC","Bitcoin",1), ("ETH","Ethereum",2), ("BNB","BNB",3),
            ("SOL","Solana",4),  ("XRP","XRP",5),      ("ADA","Cardano",6),
            ("AVAX","Avalanche",7), ("DOT","Polkadot",8), ("MATIC","Polygon",9),
            ("LINK","Chainlink",10),
        ]
        return [
            CryptoAsset(rank=r, symbol=s, name=n, market_cap=0, price=0, slug=s.lower())
            for s, n, r in demo
        ]

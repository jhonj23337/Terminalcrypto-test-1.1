"""
TerminalCrypto · backend/services/asset_scanner.py

Scanner principal. Coordina:
  1. CoinMarketCap  -> obtiene lista top 1000
  2. BinanceDataProvider -> obtiene OHLCV por activo
  3. VMCEngine -> analiza senales
  4. ConvictionScoreEngine -> calcula score final
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Optional

from analysis_engine.vmc_core_engine import VMCEngine, MultiTimeframeResult
from analysis_engine.vmc_core_engine.models import Timeframe
from analysis_engine.conviction_score.engine import (
    ConvictionScoreEngine, MarketContext, ConvictionScoreResult
)
from backend.services.data_provider import BinanceDataProvider
from backend.services.cmc_provider  import CoinMarketCapProvider, CryptoAsset

logger = logging.getLogger(__name__)
DELAY_BETWEEN_ASSETS: float = 0.3


@dataclass
class ScanResult:
    asset:      CryptoAsset
    mtf_result: MultiTimeframeResult
    conviction: ConvictionScoreResult


class AssetScanner:
    """
    Escanea lotes de activos y devuelve los que tienen senal VMC activa.
    Flujo: CMC rank list -> OHLCV (1D/1W/1M) -> VMC Engine -> Conviction Score
    """

    def __init__(
        self,
        data_provider:     BinanceDataProvider,
        cmc_provider:      CoinMarketCapProvider,
        vmc_engine:        VMCEngine,
        conviction_engine: ConvictionScoreEngine,
    ) -> None:
        self._data       = data_provider
        self._cmc        = cmc_provider
        self._vmc        = vmc_engine
        self._conviction = conviction_engine

    def scan_top_200(self, context: Optional[MarketContext] = None) -> list[ScanResult]:
        assets = self._cmc.get_top_200()
        logger.info("Escaneando top 200 -- %d activos", len(assets))
        return self._scan_assets(assets, context)

    def scan_emerging(self, context: Optional[MarketContext] = None) -> list[ScanResult]:
        assets = self._cmc.get_emerging()
        logger.info("Escaneando emerging -- %d activos", len(assets))
        return self._scan_assets(assets, context)

    def scan_high_opportunity(self, context: Optional[MarketContext] = None) -> list[ScanResult]:
        assets = self._cmc.get_high_opportunity()
        logger.info("Escaneando high opportunity -- %d activos", len(assets))
        return self._scan_assets(assets, context)

    def scan_all(self, context: Optional[MarketContext] = None) -> list[ScanResult]:
        assets = self._cmc.get_top_1000()
        logger.info("Escaneo completo -- %d activos", len(assets))
        return self._scan_assets(assets, context)

    def scan_symbol(self, symbol: str, context: Optional[MarketContext] = None) -> Optional[ScanResult]:
        fake_asset = CryptoAsset(rank=0, symbol=symbol.upper(), name=symbol,
                                 market_cap=0, price=0, slug=symbol.lower())
        results = self._scan_assets([fake_asset], context)
        return results[0] if results else None

    def _scan_assets(
        self, assets: list[CryptoAsset], context: Optional[MarketContext]
    ) -> list[ScanResult]:
        results: list[ScanResult] = []
        for i, asset in enumerate(assets, 1):
            result = self._scan_single(asset, context)
            if result:
                results.append(result)
                logger.info(
                    "[%d/%d] SENAL %s | %s | Conv: %.1f",
                    i, len(assets), asset.symbol,
                    result.mtf_result.hierarchy.value,
                    result.conviction.final_score,
                )
            else:
                logger.debug("[%d/%d] sin senal %s", i, len(assets), asset.symbol)

            time.sleep(DELAY_BETWEEN_ASSETS * 3 if i % 10 == 0 else DELAY_BETWEEN_ASSETS)

        results.sort(key=lambda r: r.conviction.final_score, reverse=True)
        logger.info("Escaneo completado: %d senales de %d activos", len(results), len(assets))
        return results

    def _scan_single(
        self, asset: CryptoAsset, context: Optional[MarketContext]
    ) -> Optional[ScanResult]:
        try:
            data  = self._data.get_ohlcv_all_timeframes(asset.symbol)
            df_1d = data.get(Timeframe.DAILY)
            if df_1d is None:
                return None

            mtf = self._vmc.analyze_asset(
                symbol     = asset.symbol,
                df_daily   = df_1d,
                df_weekly  = data.get(Timeframe.WEEKLY),
                df_monthly = data.get(Timeframe.MONTHLY),
            )
            if mtf is None:
                return None

            conviction = self._conviction.calculate(mtf, context)
            return ScanResult(asset=asset, mtf_result=mtf, conviction=conviction)

        except Exception as exc:
            logger.error("Error escaneando %s: %s", asset.symbol, exc)
            return None

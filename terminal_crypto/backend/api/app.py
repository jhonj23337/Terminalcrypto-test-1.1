"""
TerminalCrypto · backend/api/app.py
Aplicación FastAPI principal con inyección de dependencias.
Iniciar con: uvicorn backend.api.app:app --reload
"""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.core.config               import get_settings
from backend.services.signal_store     import SignalStore
from backend.services.context_builder  import ContextBuilder
from backend.services.data_provider    import BinanceDataProvider
from backend.services.cmc_provider     import CoinMarketCapProvider
from backend.services.asset_scanner    import AssetScanner
from analysis_engine.vmc_core_engine   import VMCEngine
from analysis_engine.conviction_score.engine import ConvictionScoreEngine
from context_modules.market_phase_engine     import MarketPhaseEngine
from context_modules.liquidity_monitor       import LiquidityMonitor

logger = logging.getLogger(__name__)

# ── Singletons compartidos ────────────────────
signal_store      = SignalStore()
settings          = get_settings()

data_provider     = BinanceDataProvider(
    settings.binance_api_key, settings.binance_api_secret
)
cmc_provider      = CoinMarketCapProvider(settings.coinmarketcap_api_key)
vmc_engine        = VMCEngine()
conviction_engine = ConvictionScoreEngine()
phase_engine      = MarketPhaseEngine(settings.coinmarketcap_api_key)
liquidity_monitor = LiquidityMonitor()
ctx_builder       = ContextBuilder(
    cmc_api_key  = settings.coinmarketcap_api_key,
    binance_key  = settings.binance_api_key,
    binance_sec  = settings.binance_api_secret,
)
scanner = AssetScanner(data_provider, cmc_provider, vmc_engine, conviction_engine)


# ── Lifespan ──────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Inicialización y cierre de la aplicación."""
    logger.info("TerminalCrypto API iniciando...")
    ctx_builder.build_global_context()
    yield
    logger.info("TerminalCrypto API cerrando...")


# ── App ───────────────────────────────────────

app = FastAPI(
    title       = "TerminalCrypto API",
    description = "Plataforma de inteligencia de mercado crypto — VMC Cipher B",
    version     = "1.0.0",
    lifespan    = lifespan,
    docs_url    = "/docs",
    redoc_url   = "/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins     = ["*"],   # En producción: dominio del frontend
    allow_credentials = True,
    allow_methods     = ["*"],
    allow_headers     = ["*"],
)


# ── Inyección de dependencias ─────────────────

from fastapi import Depends
from backend.api.routes import router

def get_store()            -> SignalStore:      return signal_store
def get_phase_engine()     -> MarketPhaseEngine: return phase_engine
def get_liquidity()        -> LiquidityMonitor:  return liquidity_monitor

# Re-registrar rutas con dependencias inyectadas
from fastapi import APIRouter
import backend.api.routes as route_module

# Patch de dependencias
route_module.SignalStore      = get_store
route_module.MarketPhaseEngine = get_phase_engine
route_module.LiquidityMonitor  = get_liquidity

app.include_router(router)


# ── Endpoints adicionales ─────────────────────

@app.get("/", tags=["Root"])
async def root():
    return {
        "app":     "TerminalCrypto",
        "version": "1.0.0",
        "docs":    "/docs",
        "signals": signal_store.count,
    }


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error("Error no manejado: %s", exc)
    return JSONResponse(
        status_code=500,
        content={"success": False, "message": str(exc)},
    )

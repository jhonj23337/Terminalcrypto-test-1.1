"""
TerminalCrypto · backend/api/routes.py
Todos los endpoints FastAPI del sistema.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse

from backend.models.schemas   import (
    SignalSchema, ScoreBreakdown, DominanceSchema,
    LiquiditySchema, DashboardSummary, HealthCheck
)
from backend.services.signal_store    import SignalStore
from backend.services.asset_scanner   import ScanResult
from context_modules.narrative_scanner import NarrativeScanner

logger  = logging.getLogger(__name__)
router  = APIRouter(prefix="/api/v1")
ns      = NarrativeScanner()


# ── Utilidades ───────────────────────────────

def scan_to_schema(res: ScanResult) -> SignalSchema:
    """Convierte un ScanResult al schema de la API."""
    mtf  = res.mtf_result
    conv = res.conviction
    sig  = mtf.daily
    narr = ns.classify(res.asset.symbol)

    return SignalSchema(
        symbol        = res.asset.symbol,
        rank          = res.asset.rank,
        name          = res.asset.name,
        timeframe     = sig.timeframe.value if sig else "1D",
        signal_type   = sig.signal_type.value if sig else "buy",
        hierarchy     = mtf.hierarchy.value,
        conviction    = conv.final_score,
        price         = sig.price if sig else 0.0,
        divergence    = sig.divergence.value if sig else "none",
        narrative     = narr.narrative.value,
        is_trending   = narr.is_trending,
        confirmed_tfs = mtf.confirmed_timeframes,
        wt1           = sig.wt1 if sig else 0.0,
        wt2           = sig.wt2 if sig else 0.0,
        mfi           = sig.mfi if sig else 0.0,
        notes         = sig.notes if sig else "",
        detected_at   = sig.detected_at if sig else datetime.utcnow(),
        score_breakdown = ScoreBreakdown(
            vmc_base         = conv.vmc_base,
            divergence_bonus = conv.divergence_bonus,
            volume_bonus     = conv.volume_bonus,
            oi_bonus         = conv.oi_bonus,
            funding_bonus    = conv.funding_bonus,
            dominance_bonus  = conv.dominance_bonus,
            narrative_bonus  = conv.narrative_bonus,
        )
    )


# ── Health ───────────────────────────────────

@router.get("/health", response_model=HealthCheck, tags=["Sistema"])
async def health_check():
    """Estado del sistema."""
    return HealthCheck(
        status     = "ok",
        version    = "1.0.0",
        binance_ok = True,
        cmc_ok     = True,
    )


# ── Señales ──────────────────────────────────

@router.get("/signals", tags=["Señales"])
async def get_all_signals(
    store: SignalStore,
    hierarchy: Optional[str] = Query(None, description="Filtrar por A+, A, B, C"),
    limit:     int           = Query(50,   description="Máximo de resultados"),
):
    """
    Todas las señales VMC activas, ordenadas por conviction.
    Opcionalmente filtradas por jerarquía.
    """
    if hierarchy:
        results = store.get_by_hierarchy(hierarchy)
    else:
        results = store.get_top_n(limit)

    return {"success": True, "data": [scan_to_schema(r) for r in results[:limit]]}


@router.get("/signals/top200", tags=["Señales"])
async def get_top200_signals(store: SignalStore):
    """Señales del mercado principal (top 200 CoinMarketCap)."""
    results = store.get_top_200()
    return {"success": True, "data": [scan_to_schema(r) for r in results]}


@router.get("/signals/emerging", tags=["Señales"])
async def get_emerging_signals(store: SignalStore):
    """Señales del mercado emergente (posiciones 200–1000)."""
    results = store.get_emerging()
    return {"success": True, "data": [scan_to_schema(r) for r in results]}


@router.get("/signals/{symbol}", tags=["Señales"])
async def get_signal_by_symbol(symbol: str, store: SignalStore):
    """Señal activa de un símbolo específico."""
    result = store.get_by_symbol(symbol.upper())
    if not result:
        raise HTTPException(status_code=404, detail=f"Sin señal activa para {symbol}")
    return {"success": True, "data": scan_to_schema(result)}


# ── Mercado ──────────────────────────────────

@router.get("/market/dominance", tags=["Mercado"])
async def get_dominance(phase_engine):
    """Dominancias actuales: BTC.D, ETH.D, OTHERS.D, OTHERSBTC, Altseason."""
    result = phase_engine.analyze()
    d      = result.dominance
    return {
        "success": True,
        "data": DominanceSchema(
            btc_dominance    = d.btc_dominance,
            eth_dominance    = d.eth_dominance,
            usdt_dominance   = d.usdt_dominance,
            others_dominance = d.others_dominance,
            altseason_index  = d.altseason_index,
            total_market_cap = d.total_market_cap,
            othersbtc        = result.othersbtc,
            phase            = result.phase.value,
            capital_flow     = result.capital_flow.value,
            altseason_active = result.altseason_active,
            interpretation   = result.ai_interpretation,
        )
    }


@router.get("/market/liquidity", tags=["Mercado"])
async def get_liquidity(liquidity_monitor):
    """Estado de liquidez global (USCBBS / Fed Balance Sheet)."""
    result = liquidity_monitor.analyze()
    d      = result.data
    return {
        "success": True,
        "data": LiquiditySchema(
            current_value      = d.current_value,
            weekly_change      = d.weekly_change,
            monthly_change     = d.monthly_change,
            yearly_change      = d.yearly_change,
            state              = result.state.value,
            trend_weeks        = d.trend_weeks,
            crypto_correlation = result.crypto_correlation,
            interpretation     = result.interpretation,
            last_updated       = d.last_updated,
        )
    }


# ── Dashboard ─────────────────────────────────

@router.get("/dashboard/summary", tags=["Dashboard"])
async def get_dashboard_summary(store: SignalStore, phase_engine):
    """Resumen general para el Home del dashboard."""
    summary = store.summary()
    phase   = phase_engine.analyze()
    top     = store.get_top_n(1)

    return {
        "success": True,
        "data": DashboardSummary(
            total_signals   = summary["total"],
            signals_aplus   = summary["A+"],
            signals_a       = summary["A"],
            signals_b       = summary["B"],
            top_conviction  = scan_to_schema(top[0]) if top else None,
            market_phase    = phase.phase.value,
            altseason_index = phase.dominance.altseason_index,
            altseason_active= phase.altseason_active,
            liquidity_state = "unknown",
            last_scan       = summary["last_scan"],
        )
    }

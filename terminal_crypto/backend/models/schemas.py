"""
TerminalCrypto · backend/models/schemas.py
Schemas Pydantic para todas las respuestas de la API.
Definen el contrato exacto entre backend y frontend.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


# ── Señales ──────────────────────────────────

class SignalSchema(BaseModel):
    symbol:          str
    rank:            int
    name:            str
    timeframe:       str
    signal_type:     str             # buy / sell
    hierarchy:       str             # A+ / A / B / C
    conviction:      float
    price:           float
    divergence:      str
    narrative:       str
    is_trending:     bool
    confirmed_tfs:   int             # temporalidades confirmadas (1-3)
    wt1:             float
    wt2:             float
    mfi:             float
    notes:           str
    detected_at:     datetime
    score_breakdown: ScoreBreakdown


class ScoreBreakdown(BaseModel):
    vmc_base:         float
    divergence_bonus: float
    volume_bonus:     float
    oi_bonus:         float
    funding_bonus:    float
    dominance_bonus:  float
    narrative_bonus:  float


# ── Mercado ──────────────────────────────────

class DominanceSchema(BaseModel):
    btc_dominance:    float
    eth_dominance:    float
    usdt_dominance:   float
    others_dominance: float
    altseason_index:  float
    total_market_cap: float
    othersbtc:        float
    phase:            str
    capital_flow:     str
    altseason_active: bool
    interpretation:   str


class LiquiditySchema(BaseModel):
    current_value:    float          # en millones USD
    weekly_change:    float
    monthly_change:   float
    yearly_change:    float
    state:            str            # qe / qt / neutral
    trend_weeks:      int
    crypto_correlation: str
    interpretation:   str
    last_updated:     str


# ── Resumen del dashboard ─────────────────────

class DashboardSummary(BaseModel):
    total_signals:      int
    signals_aplus:      int
    signals_a:          int
    signals_b:          int
    top_conviction:     Optional[SignalSchema]
    market_phase:       str
    altseason_index:    float
    altseason_active:   bool
    liquidity_state:    str
    last_scan:          Optional[datetime]


# ── Performance ──────────────────────────────

class PerformanceSchema(BaseModel):
    win_rate:          float         # 0-100
    profit_factor:     float
    sharpe_ratio:      float
    avg_drawdown:      float
    total_signals:     int
    winning_signals:   int
    losing_signals:    int
    avg_conviction:    float


# ── Respuestas genéricas ──────────────────────

class APIResponse(BaseModel):
    success: bool = True
    data:    object = None
    message: str = ""


class HealthCheck(BaseModel):
    status:      str = "ok"
    version:     str = "1.0.0"
    binance_ok:  bool = False
    cmc_ok:      bool = False
    timestamp:   datetime = Field(default_factory=datetime.utcnow)

"""
TerminalCrypto · tests/unit/test_fase4.py
Tests unitarios de los modulos de contexto (Fase 4).
"""

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../.."))

import pytest
from context_modules.narrative_scanner   import NarrativeScanner, Narrative
from context_modules.market_phase_engine import MarketPhaseEngine, MarketPhase, CapitalFlow, DominanceData
from context_modules.liquidity_monitor   import LiquidityMonitor, LiquidityState, LiquidityData
from context_modules.smart_money_tracker import SmartMoneySignal


# ── Narrative Scanner ────────────────────────

class TestNarrativeScanner:

    def test_clasifica_activo_conocido(self):
        ns  = NarrativeScanner()
        res = ns.classify("SOL")
        assert res.narrative == Narrative.LAYER_1
        assert res.narrative_score > 0

    def test_activo_desconocido_retorna_unknown(self):
        ns  = NarrativeScanner()
        res = ns.classify("XXXXXXX")
        assert res.narrative == Narrative.UNKNOWN
        assert res.narrative_score == 0.0

    def test_trending_bonus_aplicado(self):
        ns  = NarrativeScanner()
        # TAO es AI — debe estar trending
        res = ns.classify("TAO")
        assert res.narrative == Narrative.AI_BIG_DATA
        if res.is_trending:
            # Con trending bonus el score debe ser > base
            assert res.narrative_score > 9.0

    def test_classify_batch(self):
        ns      = NarrativeScanner()
        symbols = ["ETH", "UNI", "PEPE", "LDO"]
        results = ns.classify_batch(symbols)
        assert len(results) == 4
        assert results["ETH"].narrative  == Narrative.LAYER_1
        assert results["UNI"].narrative  == Narrative.DEFI
        assert results["PEPE"].narrative == Narrative.MEME
        assert results["LDO"].narrative  == Narrative.LIQUID_STAKING

    def test_get_trending_assets_no_vacio(self):
        ns      = NarrativeScanner()
        assets  = ns.get_trending_assets()
        assert len(assets) > 0

    def test_get_by_narrative(self):
        ns     = NarrativeScanner()
        defi   = ns.get_by_narrative(Narrative.DEFI)
        assert "UNI"  in defi
        assert "AAVE" in defi

    def test_update_trending(self):
        ns = NarrativeScanner()
        ns.update_trending({Narrative.MEME})
        res = ns.classify("PEPE")
        assert res.is_trending is True
        res2 = ns.classify("SOL")
        assert res2.is_trending is False

    def test_score_en_rango_valido(self):
        ns = NarrativeScanner()
        for symbol in ["BTC", "ETH", "SOL", "TAO", "ARB", "PEPE"]:
            res = ns.classify(symbol)
            assert 0.0 <= res.narrative_score <= 10.0, \
                f"Score fuera de rango para {symbol}: {res.narrative_score}"


# ── Market Phase Engine ──────────────────────

class TestMarketPhaseEngine:

    def _make_engine_with_demo(self):
        """Engine sin API key — usa datos demo."""
        return MarketPhaseEngine(cmc_api_key="")

    def test_clasifica_altseason(self):
        engine = self._make_engine_with_demo()
        # Altseason: BTC.D < 40% Y OTHERS.D > 50%
        d = DominanceData(btc_dominance=37.0, eth_dominance=16.0,
                          usdt_dominance=4.0, usdc_dominance=1.0,
                          others_dominance=52.0)
        phase = engine._classify_phase(d)
        assert phase == MarketPhase.ALTSEASON

    def test_clasifica_btc_season(self):
        engine = self._make_engine_with_demo()
        d = DominanceData(btc_dominance=60.0, eth_dominance=13.0,
                          usdt_dominance=4.0, usdc_dominance=1.0,
                          others_dominance=22.0)
        phase = engine._classify_phase(d)
        assert phase == MarketPhase.BTC_SEASON

    def test_clasifica_stablecoin_flee(self):
        engine = self._make_engine_with_demo()
        d = DominanceData(btc_dominance=40.0, eth_dominance=14.0,
                          usdt_dominance=12.0, usdc_dominance=5.0,
                          others_dominance=29.0)
        phase = engine._classify_phase(d)
        assert phase == MarketPhase.STABLECOIN_FLEE

    def test_capital_flow_into_btc(self):
        engine = self._make_engine_with_demo()
        d = DominanceData(btc_dominance=55.0, eth_dominance=14.0,
                          usdt_dominance=4.0, usdc_dominance=1.0,
                          others_dominance=26.0)
        flow = engine._classify_capital_flow(d)
        assert flow == CapitalFlow.INTO_BTC

    def test_othersbtc_calculo(self):
        engine = self._make_engine_with_demo()
        d = DominanceData(btc_dominance=50.0, others_dominance=30.0,
                          total_market_cap=2_000_000_000_000)
        ratio = engine._calculate_othersbtc(d)
        # others = 30% / btc = 50% → ratio = 0.6
        assert abs(ratio - 0.6) < 0.01

    def test_altseason_index_en_rango(self):
        for btc_d, others_d in [(40, 45), (55, 25), (30, 55)]:
            idx = MarketPhaseEngine._estimate_altseason_index(btc_d, others_d)
            assert 0.0 <= idx <= 100.0

    def test_analyze_demo_retorna_resultado(self):
        """Sin API key usa datos demo y debe retornar resultado valido."""
        engine = self._make_engine_with_demo()
        result = engine.analyze()
        assert result is not None
        assert result.phase is not None
        assert result.capital_flow is not None
        assert isinstance(result.othersbtc, float)

    def test_is_favorable_altseason(self):
        engine = self._make_engine_with_demo()
        d = DominanceData(btc_dominance=38.0, eth_dominance=18.0,
                          usdt_dominance=4.0, usdc_dominance=1.0,
                          others_dominance=39.0, altseason_index=80.0)
        from context_modules.market_phase_engine.engine import MarketPhaseResult
        result = MarketPhaseResult(
            dominance    = d,
            phase        = MarketPhase.ALTSEASON,
            capital_flow = CapitalFlow.INTO_ALTCOINS,
            othersbtc    = 0.8,
        )
        assert result.is_favorable_for_altcoins is True


# ── Liquidity Monitor ────────────────────────

class TestLiquidityMonitor:

    def test_clasifica_qe(self):
        monitor = LiquidityMonitor()
        d = LiquidityData(
            current_value=7_300_000, previous_value=7_200_000,
            weekly_change=100_000, monthly_change=400_000, yearly_change=500_000
        )
        state = monitor._classify_state(d)
        assert state == LiquidityState.QE

    def test_clasifica_qt(self):
        monitor = LiquidityMonitor()
        d = LiquidityData(
            current_value=7_000_000, previous_value=7_100_000,
            weekly_change=-100_000, monthly_change=-400_000, yearly_change=-800_000
        )
        state = monitor._classify_state(d)
        assert state == LiquidityState.QT

    def test_clasifica_neutral(self):
        monitor = LiquidityMonitor()
        d = LiquidityData(
            current_value=7_200_000, previous_value=7_201_000,
            weekly_change=-1_000, monthly_change=5_000, yearly_change=10_000
        )
        state = monitor._classify_state(d)
        assert state == LiquidityState.NEUTRAL

    def test_analyze_demo_retorna_resultado(self):
        """Sin API key usa datos demo."""
        monitor = LiquidityMonitor()
        result  = monitor.analyze()
        assert result is not None
        assert result.state is not None
        assert result.interpretation != ""
        assert result.crypto_correlation != ""

    def test_uscbbs_no_afecta_conviction(self):
        """Verificar que LiquidityResult NO tiene conviction_impact."""
        from context_modules.liquidity_monitor.monitor import LiquidityResult
        fields = [f for f in LiquidityResult.__dataclass_fields__]
        assert "conviction_impact" not in fields, \
            "USCBBS no debe afectar el Conviction Score segun el PRD"

    def test_count_trend_weeks(self):
        monitor = LiquidityMonitor()
        # Valores descendentes -> tendencia a la baja
        values = [100, 95, 90, 85, 80, 75, 70]
        trend  = monitor._count_trend_weeks(values)
        assert trend >= 3


# ── Smart Money Signal (estructura) ─────────

class TestSmartMoneySignal:

    def test_signal_defaults(self):
        sig = SmartMoneySignal(symbol="SOL")
        assert sig.smart_money_score == 0.0
        assert sig.signal_direction  == "neutral"
        assert sig.notes             == []

    def test_signal_con_funding_negativo(self):
        from context_modules.smart_money_tracker.tracker import SmartMoneyTracker
        tracker = SmartMoneyTracker()
        result  = SmartMoneySignal(symbol="BTC", funding_rate=-0.015)
        result  = tracker._calculate_score(result)
        assert result.smart_money_score >= 4.0
        assert result.signal_direction == "bullish"

    def test_signal_con_volumen_anomalo(self):
        from context_modules.smart_money_tracker.tracker import SmartMoneyTracker
        tracker = SmartMoneyTracker()
        result  = SmartMoneySignal(
            symbol="ETH", volume_anomaly=True,
            volume_change_pct=120.0, funding_rate=-0.003
        )
        result = tracker._calculate_score(result)
        assert result.smart_money_score > 3.0


# ── Runner ───────────────────────────────────

if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])

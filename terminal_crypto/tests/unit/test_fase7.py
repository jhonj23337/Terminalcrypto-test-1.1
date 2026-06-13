"""
TerminalCrypto · tests/unit/test_fase7.py
Tests unitarios del Backtesting Engine y Signal Performance Tracker.
"""

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../.."))

import pytest
import numpy as np
import pandas as pd
from datetime import datetime, timedelta

from analysis_engine.backtesting import (
    BacktestEngine, BacktestConfig, BacktestMetrics,
    SignalPerformanceTracker, TradeResult
)
from analysis_engine.vmc_core_engine import VMCEngine
from analysis_engine.vmc_core_engine.models import Timeframe


# ── Fixtures ─────────────────────────────────

def make_ohlcv(n: int = 300, trend: float = -1.5, seed: int = 42) -> pd.DataFrame:
    """Genera DataFrame OHLCV con tendencia bajista para forzar oversold."""
    rng    = np.random.default_rng(seed)
    dates  = [datetime(2023, 1, 1) + timedelta(days=i) for i in range(n)]
    closes = [200.0]
    for _ in range(n - 1):
        closes.append(max(closes[-1] + trend + rng.normal(0, 0.8), 0.5))
    closes = np.array(closes)
    return pd.DataFrame({
        "open":   closes - rng.uniform(0.1, 0.5, n),
        "high":   closes + rng.uniform(0.2, 1.5, n),
        "low":    closes - rng.uniform(0.2, 1.5, n),
        "close":  closes,
        "volume": rng.uniform(5000, 50000, n),
    }, index=pd.to_datetime(dates))


def make_trade(
    symbol: str = "SOL",
    pnl:    float = 10.0,
    hierarchy: str = "A+",
    conviction: float = 80.0,
    divergence: str = "bullish",
    signal_type: str = "buy",
    outcome: str = "win",
) -> TradeResult:
    return TradeResult(
        symbol=symbol, signal_type=signal_type, hierarchy=hierarchy,
        conviction=conviction, entry_price=100.0,
        exit_price=100.0 * (1 + pnl/100),
        pnl_pct=pnl, outcome=outcome, hold_candles=5,
        entry_date="2024-01-01", exit_date="2024-01-06",
        divergence=divergence,
    )


# ── BacktestConfig ────────────────────────────

class TestBacktestConfig:

    def test_defaults_razonables(self):
        cfg = BacktestConfig()
        assert cfg.take_profit_pct > 0
        assert cfg.stop_loss_pct   > 0
        assert cfg.max_hold_candles > 0
        assert cfg.commission_pct  >= 0

    def test_ratio_riesgo_recompensa(self):
        """TP debe ser mayor que SL para tener sentido."""
        cfg = BacktestConfig()
        assert cfg.take_profit_pct > cfg.stop_loss_pct

    def test_personalizable(self):
        cfg = BacktestConfig(take_profit_pct=20.0, stop_loss_pct=5.0)
        assert cfg.take_profit_pct == 20.0
        assert cfg.stop_loss_pct   == 5.0


# ── BacktestEngine ────────────────────────────

class TestBacktestEngine:

    def test_run_retorna_metrics(self):
        engine  = BacktestEngine(VMCEngine())
        df      = make_ohlcv(300)
        config  = BacktestConfig(min_conviction=30.0)
        metrics = engine.run("TEST", df, config)
        assert isinstance(metrics, BacktestMetrics)
        assert metrics.symbol == "TEST"

    def test_insuficientes_velas_retorna_sin_trades(self):
        engine  = BacktestEngine(VMCEngine())
        df      = make_ohlcv(n=50)
        metrics = engine.run("TEST", df)
        assert metrics.total_trades == 0

    def test_metricas_consistentes(self):
        engine  = BacktestEngine(VMCEngine())
        df      = make_ohlcv(400, trend=-2.0, seed=10)
        config  = BacktestConfig(min_conviction=20.0)
        m       = engine.run("TEST", df, config)

        if m.total_trades > 0:
            assert m.winning_trades + m.losing_trades + m.timeout_trades == m.total_trades
            assert 0.0 <= m.win_rate <= 100.0
            assert m.profit_factor >= 0
            assert m.max_drawdown  <= 0
            assert m.best_trade_pct >= m.worst_trade_pct

    def test_win_rate_calculo_correcto(self):
        engine = BacktestEngine(VMCEngine())
        trades = [
            make_trade(pnl=10.0, outcome="win"),
            make_trade(pnl=12.0, outcome="win"),
            make_trade(pnl=-5.0, outcome="loss"),
            make_trade(pnl=-3.0, outcome="loss"),
        ]
        m = engine._calculate_metrics("X", trades)
        assert m.win_rate == 50.0
        assert m.total_trades == 4

    def test_profit_factor_calculo(self):
        engine = BacktestEngine(VMCEngine())
        trades = [
            make_trade(pnl=20.0, outcome="win"),
            make_trade(pnl=-5.0, outcome="loss"),
        ]
        m = engine._calculate_metrics("X", trades)
        # gross_profit=20, gross_loss=5 → PF=4.0
        assert abs(m.profit_factor - 4.0) < 0.01

    def test_sin_trades_metrics_en_cero(self):
        engine = BacktestEngine(VMCEngine())
        m      = engine._calculate_metrics("X", [])
        assert m.total_trades  == 0
        assert m.win_rate      == 0.0
        assert m.profit_factor == 0.0

    def test_run_batch_retorna_reporte(self):
        engine  = BacktestEngine(VMCEngine())
        config  = BacktestConfig(min_conviction=20.0)
        datasets = {
            "BTC": make_ohlcv(300, trend=-1.5, seed=1),
            "ETH": make_ohlcv(300, trend=-1.8, seed=2),
        }
        report = engine.run_batch(datasets, config)
        assert len(report.metrics) == 2
        assert report.total_trades >= 0


# ── SignalPerformanceTracker ──────────────────

class TestSignalPerformanceTracker:

    def _tracker_with_trades(self) -> SignalPerformanceTracker:
        tracker = SignalPerformanceTracker()
        m = BacktestMetrics(symbol="MIX", trades=[
            make_trade("A",  pnl=15.0, hierarchy="A+", conviction=88, divergence="bullish"),
            make_trade("B",  pnl=12.0, hierarchy="A+", conviction=85, divergence="bullish"),
            make_trade("C",  pnl=-5.0, hierarchy="A",  conviction=70, divergence="none"),
            make_trade("D",  pnl=18.0, hierarchy="A",  conviction=72, divergence="bearish"),
            make_trade("E",  pnl=-7.0, hierarchy="B",  conviction=55, divergence="none"),
            make_trade("F",  pnl=10.0, hierarchy="B",  conviction=52, divergence="none"),
            make_trade("G",  pnl=-4.0, hierarchy="A+", conviction=90, divergence="hidden_bullish"),
            make_trade("H",  pnl=20.0, hierarchy="A+", conviction=92, divergence="bullish"),
        ])
        tracker.add_metrics(m)
        return tracker

    def test_by_hierarchy_retorna_segmentos(self):
        tracker  = self._tracker_with_trades()
        segments = tracker.by_hierarchy()
        names    = [s.segment_name for s in segments]
        assert "A+" in names
        assert "A"  in names
        assert "B"  in names

    def test_win_rate_en_rango_valido(self):
        tracker  = self._tracker_with_trades()
        for seg in tracker.by_hierarchy():
            assert 0.0 <= seg.win_rate <= 100.0

    def test_by_signal_type(self):
        tracker  = self._tracker_with_trades()
        segments = tracker.by_signal_type()
        assert len(segments) >= 1

    def test_by_conviction_range(self):
        tracker  = self._tracker_with_trades()
        segments = tracker.by_conviction_range()
        assert len(segments) >= 1

    def test_optimal_conviction_en_rango(self):
        tracker    = self._tracker_with_trades()
        opt        = tracker.optimal_conviction_threshold()
        assert 40.0 <= opt <= 90.0

    def test_best_patterns_retorna_lista(self):
        tracker   = self._tracker_with_trades()
        # Agregar más trades del mismo patrón para superar mínimo de 3
        m2 = BacktestMetrics(symbol="EXTRA", trades=[
            make_trade("X", pnl=11.0, hierarchy="A+", divergence="bullish"),
            make_trade("Y", pnl=13.0, hierarchy="A+", divergence="bullish"),
        ])
        tracker.add_metrics(m2)
        patterns = tracker.best_patterns(3)
        assert isinstance(patterns, list)
        if patterns:
            assert "pattern"  in patterns[0]
            assert "win_rate" in patterns[0]
            assert "trades"   in patterns[0]

    def test_summary_report_no_vacio(self):
        tracker = self._tracker_with_trades()
        report  = tracker.summary_report()
        assert len(report) > 50
        assert "Win Rate" in report

    def test_summary_sin_datos(self):
        tracker = SignalPerformanceTracker()
        report  = tracker.summary_report()
        assert "Sin datos" in report

    def test_add_metrics_batch(self):
        tracker = SignalPerformanceTracker()
        metrics = [
            BacktestMetrics(symbol="SOL", trades=[make_trade(pnl=10.0)]),
            BacktestMetrics(symbol="ETH", trades=[make_trade(pnl=-5.0), make_trade(pnl=8.0)]),
        ]
        tracker.add_metrics_batch(metrics)
        assert len(tracker._all_trades) == 3

    def test_segmentos_ordenados_por_win_rate(self):
        tracker  = self._tracker_with_trades()
        segments = tracker.by_hierarchy()
        win_rates = [s.win_rate for s in segments]
        assert win_rates == sorted(win_rates, reverse=True)


# ── BacktestMetrics is_profitable ────────────

class TestBacktestMetricsProperties:

    def test_is_profitable_true(self):
        m = BacktestMetrics(symbol="X", win_rate=60.0, profit_factor=1.5)
        assert m.is_profitable is True

    def test_is_profitable_false_bajo_wr(self):
        m = BacktestMetrics(symbol="X", win_rate=40.0, profit_factor=1.5)
        assert m.is_profitable is False

    def test_is_profitable_false_bajo_pf(self):
        m = BacktestMetrics(symbol="X", win_rate=60.0, profit_factor=0.8)
        assert m.is_profitable is False


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])

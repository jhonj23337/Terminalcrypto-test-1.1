"""
TerminalCrypto · analysis_engine/backtesting/performance_tracker.py

Signal Performance Tracker — evalúa el rendimiento histórico de señales
clasificadas por narrativa, temporalidad, conviction y tipo de señal.

Responde preguntas como:
  - ¿Qué narrativa tiene mejor win rate históricamente?
  - ¿Las señales A+ con divergencia bullish tienen mejor PnL?
  - ¿Cuál es la conviction óptima de entrada?
"""

from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass
from typing import Optional

from analysis_engine.backtesting.engine import TradeResult, BacktestMetrics

logger = logging.getLogger(__name__)


@dataclass
class SegmentMetrics:
    """Métricas de un segmento específico (narrativa, jerarquía, etc.)."""
    segment_name:  str
    total_trades:  int
    win_rate:      float
    avg_pnl:       float
    profit_factor: float
    best_trade:    float
    worst_trade:   float
    avg_conviction: float


class SignalPerformanceTracker:
    """
    Analiza el rendimiento de las señales VMC segmentado por
    múltiples dimensiones para identificar los mejores patrones.
    """

    def __init__(self) -> None:
        self._all_trades: list[TradeResult] = []

    def add_metrics(self, metrics: BacktestMetrics) -> None:
        """Agrega resultados de un backtest al tracker."""
        self._all_trades.extend(metrics.trades)

    def add_metrics_batch(self, metrics_list: list[BacktestMetrics]) -> None:
        """Agrega múltiples backtests."""
        for m in metrics_list:
            self.add_metrics(m)

    # ── Análisis por dimensión ───────────────────

    def by_hierarchy(self) -> list[SegmentMetrics]:
        """Rendimiento segmentado por jerarquía (A+, A, B, C)."""
        return self._segment_by(lambda t: t.hierarchy)

    def by_signal_type(self) -> list[SegmentMetrics]:
        """Rendimiento por tipo de señal (buy/sell)."""
        return self._segment_by(lambda t: t.signal_type)

    def by_divergence(self) -> list[SegmentMetrics]:
        """Rendimiento por tipo de divergencia."""
        return self._segment_by(lambda t: t.divergence)

    def by_conviction_range(self) -> list[SegmentMetrics]:
        """Rendimiento segmentado por rangos de conviction."""
        def bucket(t: TradeResult) -> str:
            c = t.conviction
            if c >= 85:   return "85-100 (Muy alto)"
            if c >= 70:   return "70-85  (Alto)"
            if c >= 55:   return "55-70  (Medio)"
            return              "< 55   (Bajo)"
        return self._segment_by(bucket)

    def by_outcome(self) -> list[SegmentMetrics]:
        """Distribución por resultado (win/loss/timeout)."""
        return self._segment_by(lambda t: t.outcome)

    def best_patterns(self, top_n: int = 5) -> list[dict]:
        """
        Identifica los N mejores patrones combinados.
        Combina jerarquía + tipo de señal + divergencia.
        """
        from collections import Counter
        pattern_trades: dict[str, list[TradeResult]] = defaultdict(list)

        for t in self._all_trades:
            key = f"{t.hierarchy} | {t.signal_type} | {t.divergence}"
            pattern_trades[key].append(t)

        results = []
        for pattern, trades in pattern_trades.items():
            if len(trades) < 3:   # mínimo 3 operaciones para ser significativo
                continue
            pnls      = [t.pnl_pct for t in trades]
            wins      = sum(1 for p in pnls if p > 0)
            win_rate  = wins / len(trades) * 100
            avg_pnl   = sum(pnls) / len(pnls)
            results.append({
                "pattern":    pattern,
                "trades":     len(trades),
                "win_rate":   round(win_rate, 1),
                "avg_pnl":    round(avg_pnl, 2),
                "total_pnl":  round(sum(pnls), 2),
            })

        return sorted(results, key=lambda r: r["win_rate"], reverse=True)[:top_n]

    def optimal_conviction_threshold(self) -> float:
        """
        Calcula el umbral de conviction que maximiza el win rate.
        Prueba umbrales de 40 a 90 en pasos de 5.
        """
        best_threshold = 50.0
        best_win_rate  = 0.0

        for threshold in range(40, 91, 5):
            trades = [t for t in self._all_trades if t.conviction >= threshold]
            if len(trades) < 5:
                continue
            win_rate = sum(1 for t in trades if t.pnl_pct > 0) / len(trades) * 100
            if win_rate > best_win_rate:
                best_win_rate  = win_rate
                best_threshold = float(threshold)

        return best_threshold

    def summary_report(self) -> str:
        """Genera un resumen textual del rendimiento global."""
        if not self._all_trades:
            return "Sin datos de rendimiento disponibles."

        total  = len(self._all_trades)
        wins   = sum(1 for t in self._all_trades if t.pnl_pct > 0)
        pnls   = [t.pnl_pct for t in self._all_trades]
        wr     = wins / total * 100
        avg    = sum(pnls) / len(pnls)
        gross_p = sum(p for p in pnls if p > 0)
        gross_l = abs(sum(p for p in pnls if p < 0))
        pf      = round(gross_p / gross_l, 2) if gross_l > 0 else float("inf")
        opt_cv  = self.optimal_conviction_threshold()

        lines = [
            f"=== Signal Performance Report ===",
            f"Total operaciones:     {total}",
            f"Win Rate global:       {wr:.1f}%",
            f"Profit Factor:         {pf}",
            f"PnL promedio:          {avg:.2f}%",
            f"Conviction optima:     >= {opt_cv:.0f}",
            f"",
            f"--- Por Jerarquia ---",
        ]
        for seg in self.by_hierarchy():
            lines.append(
                f"  {seg.segment_name:<8} WR={seg.win_rate:.1f}%  "
                f"PnL={seg.avg_pnl:.2f}%  PF={seg.profit_factor:.2f}  "
                f"n={seg.total_trades}"
            )
        lines.append(f"")
        lines.append(f"--- Mejores patrones ---")
        for p in self.best_patterns(3):
            lines.append(
                f"  {p['pattern']:<40} "
                f"WR={p['win_rate']:.1f}%  avg={p['avg_pnl']:.2f}%  n={p['trades']}"
            )

        return "\n".join(lines)

    # ── Utilidad interna ─────────────────────────

    def _segment_by(self, key_fn) -> list[SegmentMetrics]:
        """Segmenta operaciones por una función clave y calcula métricas."""
        segments: dict[str, list[TradeResult]] = defaultdict(list)
        for t in self._all_trades:
            segments[key_fn(t)].append(t)

        results = []
        for name, trades in segments.items():
            pnls   = [t.pnl_pct for t in trades]
            wins   = sum(1 for p in pnls if p > 0)
            losses = [p for p in pnls if p < 0]
            gains  = [p for p in pnls if p > 0]
            gp     = sum(gains)
            gl     = abs(sum(losses))

            results.append(SegmentMetrics(
                segment_name  = name,
                total_trades  = len(trades),
                win_rate      = round(wins / len(trades) * 100, 2),
                avg_pnl       = round(sum(pnls) / len(pnls), 4),
                profit_factor = round(gp / gl, 3) if gl > 0 else float("inf"),
                best_trade    = round(max(pnls), 4),
                worst_trade   = round(min(pnls), 4),
                avg_conviction= round(sum(t.conviction for t in trades) / len(trades), 2),
            ))

        return sorted(results, key=lambda s: s.win_rate, reverse=True)

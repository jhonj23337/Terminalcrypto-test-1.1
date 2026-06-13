"""
TerminalCrypto · analysis_engine/backtesting/engine.py

Backtesting Engine — valida el rendimiento histórico de las señales VMC.

Metodología:
  1. Toma señales históricas detectadas por el VMC Core Engine
  2. Simula la entrada al precio de la señal
  3. Mide el resultado usando un target y stop configurables
  4. Calcula métricas: Win Rate, Profit Factor, Sharpe, Drawdown

Filosofía:
  No usa datos de precio sintéticos. Siempre trabaja sobre OHLCV real
  obtenido desde Binance (misma fuente que el análisis en vivo).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Optional
import numpy as np
import pandas as pd

from analysis_engine.vmc_core_engine         import VMCEngine, MultiTimeframeResult
from analysis_engine.vmc_core_engine.models  import Timeframe, SignalType

logger = logging.getLogger(__name__)


# ── Configuración del backtest ────────────────

@dataclass
class BacktestConfig:
    """Parámetros del backtest."""
    take_profit_pct:   float = 15.0    # target de ganancia en %
    stop_loss_pct:     float = 7.0     # stop loss en %
    max_hold_candles:  int   = 30      # máximo de velas a mantener la posición
    timeframe:         Timeframe = Timeframe.DAILY
    min_conviction:    float = 50.0    # solo señales con conviction >= este valor
    commission_pct:    float = 0.1     # comisión por operación (0.1% Binance)


# ── Resultados ────────────────────────────────

@dataclass
class TradeResult:
    """Resultado de una operación individual."""
    symbol:       str
    signal_type:  str          # buy / sell
    hierarchy:    str          # A+ / A / B / C
    conviction:   float
    entry_price:  float
    exit_price:   float
    pnl_pct:      float        # rendimiento en %
    outcome:      str          # win / loss / timeout
    hold_candles: int          # cuántas velas duró
    entry_date:   str
    exit_date:    str
    divergence:   str


@dataclass
class BacktestMetrics:
    """Métricas agregadas del backtest."""
    symbol:           str
    total_trades:     int   = 0
    winning_trades:   int   = 0
    losing_trades:    int   = 0
    timeout_trades:   int   = 0

    win_rate:         float = 0.0   # % de operaciones ganadoras
    profit_factor:    float = 0.0   # ganancia bruta / pérdida bruta
    sharpe_ratio:     float = 0.0   # retorno ajustado por riesgo
    avg_pnl_pct:      float = 0.0   # PnL promedio por operación
    max_drawdown:     float = 0.0   # mayor caída desde máximo
    total_return_pct: float = 0.0   # retorno acumulado

    avg_hold_candles: float = 0.0
    best_trade_pct:   float = 0.0
    worst_trade_pct:  float = 0.0

    trades:           list[TradeResult] = field(default_factory=list)

    @property
    def is_profitable(self) -> bool:
        return self.profit_factor > 1.0 and self.win_rate > 50.0


@dataclass
class BacktestReport:
    """Reporte completo de backtest para uno o múltiples activos."""
    config:        BacktestConfig
    metrics:       list[BacktestMetrics]
    global_win_rate:     float = 0.0
    global_profit_factor: float = 0.0
    global_sharpe:        float = 0.0
    total_trades:         int  = 0
    summary:              str  = ""


class BacktestEngine:
    """
    Motor de backtesting que simula el comportamiento histórico
    de las señales VMC sobre datos OHLCV reales.

    Flujo por activo:
        1. Obtener OHLCV histórico (mínimo 200 velas)
        2. Calcular VMC sobre ventanas deslizantes
        3. Detectar señales históricas
        4. Simular entrada/salida
        5. Calcular métricas
    """

    def __init__(self, vmc_engine: VMCEngine) -> None:
        self._vmc = vmc_engine

    # ── API pública ──────────────────────────────

    def run(
        self,
        symbol: str,
        df:     pd.DataFrame,
        config: Optional[BacktestConfig] = None,
    ) -> BacktestMetrics:
        """
        Ejecuta el backtest de un activo sobre su historial OHLCV.

        Args:
            symbol: Ticker del activo
            df:     DataFrame OHLCV histórico (mínimo 200 velas)
            config: Configuración del backtest

        Returns:
            BacktestMetrics con todas las métricas calculadas.
        """
        config = config or BacktestConfig()
        trades = self._simulate_trades(symbol, df, config)
        return self._calculate_metrics(symbol, trades)

    def run_batch(
        self,
        datasets: dict[str, pd.DataFrame],
        config:   Optional[BacktestConfig] = None,
    ) -> BacktestReport:
        """
        Ejecuta backtesting sobre múltiples activos y genera reporte global.

        Args:
            datasets: {symbol: DataFrame OHLCV}
            config:   Configuración compartida
        """
        config  = config or BacktestConfig()
        metrics = []

        for symbol, df in datasets.items():
            try:
                m = self.run(symbol, df, config)
                metrics.append(m)
                logger.info(
                    "Backtest %s: %d trades | WR: %.1f%% | PF: %.2f",
                    symbol, m.total_trades, m.win_rate, m.profit_factor
                )
            except Exception as exc:
                logger.error("Error backtest %s: %s", symbol, exc)

        return self._build_report(config, metrics)

    # ── Simulación de operaciones ─────────────────

    def _simulate_trades(
        self,
        symbol: str,
        df:     pd.DataFrame,
        config: BacktestConfig,
    ) -> list[TradeResult]:
        """
        Detecta señales en ventanas deslizantes y simula operaciones.

        Ventana: las primeras 150 velas para calcular VMC,
        la siguiente para detectar si hay señal.
        Luego simula la operación en las velas siguientes.
        """
        trades   = []
        min_calc = 150   # mínimo para calcular VMC
        n        = len(df)

        if n < min_calc + config.max_hold_candles + 10:
            logger.warning("%s: datos insuficientes para backtest (%d velas)", symbol, n)
            return trades

        # Ventana deslizante: avanzar de 1 en 1 desde min_calc
        i = min_calc
        while i < n - config.max_hold_candles - 1:
            window = df.iloc[:i]

            try:
                df_calc = self._vmc._calculator.calculate(window)
            except Exception:
                i += 1
                continue

            # Detectar señal en la última vela de la ventana
            from analysis_engine.vmc_core_engine.signal_detector import VMCSignalDetector
            detector = VMCSignalDetector()
            signal   = detector.detect(df_calc, symbol, config.timeframe)

            if signal is None or signal.conviction < config.min_conviction:
                i += 1
                continue

            # Señal encontrada — simular operación
            entry_price = float(df.iloc[i]["close"])
            entry_date  = str(df.index[i])

            trade = self._simulate_single_trade(
                df          = df,
                entry_idx   = i,
                entry_price = entry_price,
                entry_date  = entry_date,
                signal      = signal,
                config      = config,
            )

            if trade:
                trades.append(trade)
                # Saltar al final de la operación para no solapar
                i += trade.hold_candles + 1
            else:
                i += 1

        return trades

    def _simulate_single_trade(
        self,
        df:          pd.DataFrame,
        entry_idx:   int,
        entry_price: float,
        entry_date:  str,
        signal,
        config:      BacktestConfig,
    ) -> Optional[TradeResult]:
        """Simula una operación individual con TP/SL/timeout."""
        if signal.signal_type == SignalType.BUY:
            tp_price = entry_price * (1 + config.take_profit_pct / 100)
            sl_price = entry_price * (1 - config.stop_loss_pct / 100)
        else:
            tp_price = entry_price * (1 - config.take_profit_pct / 100)
            sl_price = entry_price * (1 + config.stop_loss_pct / 100)

        # Buscar TP o SL en las velas siguientes
        end_idx = min(entry_idx + config.max_hold_candles, len(df) - 1)

        for j in range(entry_idx + 1, end_idx + 1):
            candle    = df.iloc[j]
            high, low = float(candle["high"]), float(candle["low"])
            exit_date = str(df.index[j])
            hold      = j - entry_idx

            if signal.signal_type == SignalType.BUY:
                if high >= tp_price:
                    pnl = config.take_profit_pct - config.commission_pct * 2
                    return self._make_trade(signal, entry_price, tp_price, pnl, "win", hold, entry_date, exit_date)
                if low <= sl_price:
                    pnl = -config.stop_loss_pct - config.commission_pct * 2
                    return self._make_trade(signal, entry_price, sl_price, pnl, "loss", hold, entry_date, exit_date)
            else:
                if low <= tp_price:
                    pnl = config.take_profit_pct - config.commission_pct * 2
                    return self._make_trade(signal, entry_price, tp_price, pnl, "win", hold, entry_date, exit_date)
                if high >= sl_price:
                    pnl = -config.stop_loss_pct - config.commission_pct * 2
                    return self._make_trade(signal, entry_price, sl_price, pnl, "loss", hold, entry_date, exit_date)

        # Timeout — cerrar al precio actual
        exit_price = float(df.iloc[end_idx]["close"])
        if signal.signal_type == SignalType.BUY:
            pnl = ((exit_price - entry_price) / entry_price * 100) - config.commission_pct * 2
        else:
            pnl = ((entry_price - exit_price) / entry_price * 100) - config.commission_pct * 2

        return self._make_trade(signal, entry_price, exit_price, pnl, "timeout",
                                config.max_hold_candles, entry_date, str(df.index[end_idx]))

    @staticmethod
    def _make_trade(signal, entry, exit_p, pnl, outcome, hold, entry_date, exit_date) -> TradeResult:
        return TradeResult(
            symbol      = signal.symbol,
            signal_type = signal.signal_type.value,
            hierarchy   = signal.hierarchy.value,
            conviction  = signal.conviction,
            entry_price = entry,
            exit_price  = exit_p,
            pnl_pct     = round(pnl, 4),
            outcome     = outcome,
            hold_candles= hold,
            entry_date  = entry_date,
            exit_date   = exit_date,
            divergence  = signal.divergence.value,
        )

    # ── Cálculo de métricas ───────────────────────

    def _calculate_metrics(
        self,
        symbol: str,
        trades: list[TradeResult],
    ) -> BacktestMetrics:
        """Calcula todas las métricas a partir de la lista de operaciones."""
        m = BacktestMetrics(symbol=symbol, trades=trades)

        if not trades:
            return m

        m.total_trades   = len(trades)
        m.winning_trades = sum(1 for t in trades if t.pnl_pct > 0)
        m.losing_trades  = sum(1 for t in trades if t.pnl_pct < 0)
        m.timeout_trades = sum(1 for t in trades if t.outcome == "timeout")

        pnls = [t.pnl_pct for t in trades]

        # Win Rate
        m.win_rate = round(m.winning_trades / m.total_trades * 100, 2)

        # Profit Factor
        gross_profit = sum(p for p in pnls if p > 0)
        gross_loss   = abs(sum(p for p in pnls if p < 0))
        m.profit_factor = round(gross_profit / gross_loss, 3) if gross_loss > 0 else float("inf")

        # Avg PnL
        m.avg_pnl_pct = round(float(np.mean(pnls)), 4)

        # Sharpe Ratio (simplificado, sin tasa libre de riesgo)
        std = float(np.std(pnls))
        m.sharpe_ratio = round(m.avg_pnl_pct / std, 4) if std > 0 else 0.0

        # Drawdown máximo
        cumulative = np.cumsum(pnls)
        peak       = np.maximum.accumulate(cumulative)
        drawdown   = cumulative - peak
        m.max_drawdown = round(float(np.min(drawdown)), 4)

        # Total return
        m.total_return_pct = round(float(np.sum(pnls)), 4)

        # Otras métricas
        m.avg_hold_candles = round(float(np.mean([t.hold_candles for t in trades])), 1)
        m.best_trade_pct   = round(max(pnls), 4)
        m.worst_trade_pct  = round(min(pnls), 4)

        return m

    def _build_report(
        self,
        config:  BacktestConfig,
        metrics: list[BacktestMetrics],
    ) -> BacktestReport:
        """Consolida métricas de múltiples activos en un reporte global."""
        if not metrics:
            return BacktestReport(config=config, metrics=[], summary="Sin datos")

        all_trades = [t for m in metrics for t in m.trades]
        total      = len(all_trades)

        if total == 0:
            return BacktestReport(config=config, metrics=metrics, summary="Sin operaciones")

        wins = sum(1 for t in all_trades if t.pnl_pct > 0)
        global_wr = round(wins / total * 100, 2)

        all_pnls     = [t.pnl_pct for t in all_trades]
        gross_profit = sum(p for p in all_pnls if p > 0)
        gross_loss   = abs(sum(p for p in all_pnls if p < 0))
        global_pf    = round(gross_profit / gross_loss, 3) if gross_loss > 0 else float("inf")

        avg_pnl    = float(np.mean(all_pnls))
        std_pnl    = float(np.std(all_pnls))
        global_sh  = round(avg_pnl / std_pnl, 4) if std_pnl > 0 else 0.0

        summary = (
            f"Backtest global — {len(metrics)} activos | "
            f"{total} operaciones | "
            f"WR: {global_wr:.1f}% | "
            f"PF: {global_pf:.2f} | "
            f"Sharpe: {global_sh:.2f}"
        )

        return BacktestReport(
            config               = config,
            metrics              = metrics,
            global_win_rate      = global_wr,
            global_profit_factor = global_pf,
            global_sharpe        = global_sh,
            total_trades         = total,
            summary              = summary,
        )

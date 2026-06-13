"""
TerminalCrypto · main.py
Punto de entrada principal — Fases 3 + 4 + 6 integradas.

Uso:
    python main.py top200
    python main.py emerging
    python main.py all
    python main.py symbol SOL
    python main.py context
    python main.py test_alerts
"""

from __future__ import annotations

import logging
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from dotenv import load_dotenv
load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("terminalcrypto")


def build_dependencies():
    from analysis_engine.vmc_core_engine         import VMCEngine
    from analysis_engine.conviction_score.engine import ConvictionScoreEngine
    from backend.services.data_provider          import BinanceDataProvider
    from backend.services.cmc_provider           import CoinMarketCapProvider
    from backend.services.asset_scanner          import AssetScanner
    from backend.services.context_builder        import ContextBuilder
    from backend.alerts.telegram_alert           import TelegramAlerter
    from backend.alerts.discord_alert            import DiscordAlerter
    from backend.alerts.alert_manager            import AlertManager, AlertRule, AlertChannel
    from backend.core.config                     import get_settings

    s = get_settings()

    ctx_builder = ContextBuilder(
        cmc_api_key  = s.coinmarketcap_api_key,
        binance_key  = s.binance_api_key,
        binance_sec  = s.binance_api_secret,
        fred_api_key = s.fred_api_key,
    )
    scanner = AssetScanner(
        data_provider     = BinanceDataProvider(s.binance_api_key, s.binance_api_secret),
        cmc_provider      = CoinMarketCapProvider(s.coinmarketcap_api_key),
        vmc_engine        = VMCEngine(),
        conviction_engine = ConvictionScoreEngine(),
    )

    # Alertas
    telegram = TelegramAlerter(s.telegram_bot_token, s.telegram_chat_id)
    discord  = DiscordAlerter(s.discord_webhook_url)

    rule = AlertRule(
        min_conviction      = s.alert_min_conviction,
        allowed_hierarchy   = s.alert_hierarchy_list,
        min_timeframes      = s.alert_min_timeframes,
        max_alerts_per_scan = s.alert_max_per_scan,
        cooldown_hours      = s.alert_cooldown_hours,
        allowed_channels    = AlertChannel.BOTH,
    )
    alert_manager = AlertManager(telegram, discord, rule)

    return scanner, ctx_builder, alert_manager


def run_scan(mode: str = "top200") -> None:
    logger.info("=" * 62)
    logger.info("  TerminalCrypto — VMC Cipher B  |  Fases 3+4+6")
    logger.info("  Modo: %s", mode.upper())
    logger.info("=" * 62)

    scanner, ctx_builder, alert_manager = build_dependencies()

    args = mode.strip().split()
    cmd  = args[0].lower()

    # Modo test alertas
    if cmd == "test_alerts":
        logger.info("Enviando mensajes de prueba...")
        alert_manager.send_test_all()
        return

    # Actualizar contexto global
    ctx_builder.build_global_context()
    logger.info("Contexto: %s", ctx_builder.get_phase_summary())
    logger.info("-" * 62)

    if cmd == "context":
        return

    if cmd == "top200":
        results = scanner.scan_top_200()
    elif cmd == "emerging":
        results = scanner.scan_emerging()
    elif cmd == "all":
        results = scanner.scan_all()
    elif cmd == "symbol" and len(args) > 1:
        symbol  = args[1].upper()
        context = ctx_builder.build_for_symbol(symbol)
        r       = scanner.scan_symbol(symbol, context)
        results = [r] if r else []
    else:
        logger.error("Modo invalido: %s", mode)
        logger.info("Modos: top200 | emerging | all | symbol <TKR> | context | test_alerts")
        return

    if not results:
        logger.info("No se encontraron senales VMC activas.")
        return

    # ── Mostrar resultados ───────────────────────
    logger.info("\n%s", "=" * 62)
    logger.info("  SENALES VMC DETECTADAS: %d", len(results))
    logger.info("%s\n", "=" * 62)

    from context_modules.narrative_scanner import NarrativeScanner
    ns = NarrativeScanner()

    for i, res in enumerate(results, 1):
        mtf  = res.mtf_result
        conv = res.conviction
        sig  = mtf.daily
        narr = ns.classify(res.asset.symbol)

        logger.info(
            "[%2d] %-8s | Rank #%-4d | %s %s",
            i, res.asset.symbol, res.asset.rank or 0,
            narr.narrative.value,
            "[TRENDING]" if narr.is_trending else ""
        )
        logger.info(
            "     Jerarquia: %-3s | Conviction: %.1f/100 | TFs: %d/3",
            mtf.hierarchy.value, conv.final_score, mtf.confirmed_timeframes,
        )
        if sig:
            logger.info(
                "     %s | Precio: %.4f | Div: %s",
                sig.signal_type.value.upper(), sig.price, sig.divergence.value
            )
        logger.info(
            "     VMC=%.0f Div=+%.0f Vol=+%.0f OI=+%.0f Fund=+%.0f Dom=+%.0f Narr=+%.0f",
            conv.vmc_base, conv.divergence_bonus, conv.volume_bonus,
            conv.oi_bonus, conv.funding_bonus, conv.dominance_bonus, conv.narrative_bonus,
        )
        logger.info("")

    # ── Enviar alertas ───────────────────────────
    logger.info("Procesando alertas...")
    metrics = alert_manager.process_scan_results(results)
    logger.info(
        "Alertas: Telegram=%d | Discord=%d | Filtradas=%d/%d",
        metrics["sent_telegram"], metrics["sent_discord"],
        metrics["filtered"], metrics["total_results"],
    )


def main() -> None:
    args = sys.argv[1:]
    if args and args[0].lower() == "backtest":
        symbol = args[1].upper() if len(args) > 1 else "BTC"
        tf     = args[2].upper() if len(args) > 2 else "1D"
        run_backtest(symbol, tf)
    else:
        mode = " ".join(args) if args else "top200"
        run_scan(mode)


if __name__ == "__main__":
    main()


def run_backtest(symbol: str, timeframe_str: str = "1D") -> None:
    """
    Ejecuta backtest de un símbolo específico.
    Uso: python main.py backtest SOL
         python main.py backtest BTC 1W
    """
    from analysis_engine.vmc_core_engine        import VMCEngine
    from analysis_engine.backtesting            import BacktestEngine, BacktestConfig, SignalPerformanceTracker
    from analysis_engine.vmc_core_engine.models import Timeframe
    from backend.services.data_provider         import BinanceDataProvider
    from backend.core.config                    import get_settings

    s  = get_settings()
    tf_map = {"1D": Timeframe.DAILY, "1W": Timeframe.WEEKLY, "1M": Timeframe.MONTHLY}
    tf = tf_map.get(timeframe_str.upper(), Timeframe.DAILY)

    logger.info("=" * 62)
    logger.info("  Backtest: %s | TF: %s", symbol.upper(), tf.value)
    logger.info("=" * 62)

    provider = BinanceDataProvider(s.binance_api_key, s.binance_api_secret)
    df       = provider.get_ohlcv(symbol.upper(), tf, limit=500)

    if df is None or df.empty:
        logger.error("No se pudieron obtener datos OHLCV para %s", symbol)
        return

    logger.info("Datos obtenidos: %d velas (%s a %s)",
                len(df), str(df.index[0])[:10], str(df.index[-1])[:10])

    config  = BacktestConfig(
        take_profit_pct  = 15.0,
        stop_loss_pct    = 7.0,
        max_hold_candles = 30,
        timeframe        = tf,
        min_conviction   = 50.0,
    )

    engine  = BacktestEngine(VMCEngine())
    metrics = engine.run(symbol.upper(), df, config)
    tracker = SignalPerformanceTracker()
    tracker.add_metrics(metrics)

    logger.info("\n%s", "=" * 62)
    logger.info("  RESULTADOS DEL BACKTEST")
    logger.info("%s\n", "=" * 62)
    logger.info("Operaciones totales:  %d", metrics.total_trades)

    if metrics.total_trades == 0:
        logger.info("Sin operaciones detectadas en el período analizado.")
        return

    logger.info("Ganadoras:            %d  (%.1f%%)", metrics.winning_trades, metrics.win_rate)
    logger.info("Perdedoras:           %d", metrics.losing_trades)
    logger.info("Timeout:              %d", metrics.timeout_trades)
    logger.info("Win Rate:             %.1f%%", metrics.win_rate)
    logger.info("Profit Factor:        %.2f", metrics.profit_factor)
    logger.info("Sharpe Ratio:         %.2f", metrics.sharpe_ratio)
    logger.info("PnL Promedio:         %.2f%%", metrics.avg_pnl_pct)
    logger.info("Retorno Total:        %.2f%%", metrics.total_return_pct)
    logger.info("Max Drawdown:         %.2f%%", metrics.max_drawdown)
    logger.info("Mejor operacion:      +%.2f%%", metrics.best_trade_pct)
    logger.info("Peor operacion:        %.2f%%", metrics.worst_trade_pct)
    logger.info("Hold promedio:         %.1f velas", metrics.avg_hold_candles)
    logger.info("")
    logger.info("Es rentable:          %s", "SI" if metrics.is_profitable else "NO")
    logger.info("")
    logger.info(tracker.summary_report())

"""
TerminalCrypto · backend/alerts/alert_manager.py

Orquestador central de alertas.
Aplica reglas de filtrado antes de enviar:
  - Conviction mínima configurable
  - Solo jerarquías seleccionadas
  - Anti-spam: no repetir la misma señal en X horas
  - Límite de alertas por ciclo

Usa TelegramAlerter y DiscordAlerter internamente.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Optional

from backend.alerts.telegram_alert  import TelegramAlerter
from backend.alerts.discord_alert   import DiscordAlerter
from backend.alerts.formatter       import AlertFormatter
from backend.services.asset_scanner import ScanResult

logger = logging.getLogger(__name__)


class AlertChannel(str, Enum):
    TELEGRAM = "telegram"
    DISCORD  = "discord"
    BOTH     = "both"


@dataclass
class AlertRule:
    """
    Regla de filtrado para el envío de alertas.
    Solo se envían alertas que pasen TODOS los filtros.
    """
    min_conviction:   float           = 60.0      # score mínimo
    allowed_hierarchy: list[str]      = field(
        default_factory=lambda: ["A+", "A"]       # solo A+ y A por defecto
    )
    min_timeframes:   int             = 2          # mínimo 2 temporalidades confirmadas
    only_buy:         bool            = False      # solo señales de compra
    only_trending:    bool            = False      # solo narrativas trending
    max_alerts_per_scan: int          = 5          # máx alertas por ciclo
    cooldown_hours:   int             = 6          # no repetir misma señal en 6h
    allowed_channels: AlertChannel    = AlertChannel.BOTH


@dataclass
class AlertRecord:
    """Registro de una alerta enviada (para anti-spam)."""
    symbol:     str
    sent_at:    datetime
    conviction: float


class AlertManager:
    """
    Gestiona el envío de alertas con reglas, anti-spam y multi-canal.

    Uso típico:
        manager = AlertManager(telegram, discord, rule)
        manager.process_scan_results(results)
    """

    def __init__(
        self,
        telegram: Optional[TelegramAlerter] = None,
        discord:  Optional[DiscordAlerter]  = None,
        rule:     Optional[AlertRule]        = None,
    ) -> None:
        self._telegram = telegram
        self._discord  = discord
        self._rule     = rule or AlertRule()
        self._sent:    list[AlertRecord] = []   # historial anti-spam

    # ── API pública ──────────────────────────────

    def process_scan_results(self, results: list[ScanResult]) -> dict:
        """
        Procesa los resultados del scanner y envía alertas
        a los canales configurados según las reglas activas.

        Returns:
            dict con métricas del envío.
        """
        filtered  = self._apply_rules(results)
        sent_tg   = 0
        sent_dc   = 0
        skipped   = len(results) - len(filtered)

        logger.info(
            "AlertManager: %d resultados → %d pasan filtros (%d omitidos)",
            len(results), len(filtered), skipped
        )

        for result in filtered:
            symbol    = result.asset.symbol
            conviction= result.conviction.final_score

            # Anti-spam
            if self._is_on_cooldown(symbol):
                logger.debug("Anti-spam: %s en cooldown", symbol)
                continue

            # Enviar a canales configurados
            channel = self._rule.allowed_channels

            if channel in (AlertChannel.TELEGRAM, AlertChannel.BOTH):
                if self._telegram and self._telegram.send_signal(result):
                    sent_tg += 1

            if channel in (AlertChannel.DISCORD, AlertChannel.BOTH):
                if self._discord and self._discord.send_signal(result):
                    sent_dc += 1

            # Registrar envío para anti-spam
            self._register_sent(symbol, conviction)

            logger.info(
                "Alerta enviada: %s | Conv: %.1f | TG: %s | DC: %s",
                symbol, conviction,
                "✓" if sent_tg else "✗",
                "✓" if sent_dc else "✗",
            )

        # Limpiar historial viejo
        self._cleanup_history()

        return {
            "total_results": len(results),
            "filtered":      len(filtered),
            "skipped":       skipped,
            "sent_telegram": sent_tg,
            "sent_discord":  sent_dc,
        }

    def send_test_all(self) -> None:
        """Envía mensaje de prueba a todos los canales configurados."""
        if self._telegram:
            ok = self._telegram.send_test()
            logger.info("Telegram test: %s", "OK" if ok else "FALLO")

        if self._discord:
            ok = self._discord.send_test()
            logger.info("Discord test: %s", "OK" if ok else "FALLO")

    def update_rule(self, rule: AlertRule) -> None:
        """Actualiza la regla de filtrado en caliente."""
        self._rule = rule
        logger.info(
            "Regla actualizada: min_conviction=%.0f hierarchies=%s",
            rule.min_conviction,
            rule.allowed_hierarchy,
        )

    def get_history(self) -> list[AlertRecord]:
        """Retorna el historial de alertas enviadas (para la UI)."""
        return list(self._sent)

    # ── Filtros ──────────────────────────────────

    def _apply_rules(self, results: list[ScanResult]) -> list[ScanResult]:
        """Aplica todas las reglas y retorna los resultados que pasan."""
        filtered = []
        rule     = self._rule

        for r in results:
            mtf  = r.mtf_result
            conv = r.conviction
            sig  = mtf.daily

            if not sig:
                continue

            # Conviction mínima
            if conv.final_score < rule.min_conviction:
                continue

            # Jerarquía permitida
            if mtf.hierarchy.value not in rule.allowed_hierarchy:
                continue

            # Temporalidades confirmadas
            if mtf.confirmed_timeframes < rule.min_timeframes:
                continue

            # Solo señales de compra
            if rule.only_buy and sig.signal_type.value != "buy":
                continue

            # Solo narrativas trending
            if rule.only_trending and conv.narrative_bonus < 3.0:
                continue

            filtered.append(r)

        # Ordenar por conviction y limitar
        filtered.sort(key=lambda r: r.conviction.final_score, reverse=True)
        return filtered[:rule.max_alerts_per_scan]

    # ── Anti-spam ────────────────────────────────

    def _is_on_cooldown(self, symbol: str) -> bool:
        """True si el símbolo fue alertado recientemente."""
        cutoff = datetime.utcnow() - timedelta(hours=self._rule.cooldown_hours)
        return any(
            r.symbol == symbol and r.sent_at > cutoff
            for r in self._sent
        )

    def _register_sent(self, symbol: str, conviction: float) -> None:
        self._sent.append(AlertRecord(
            symbol     = symbol,
            sent_at    = datetime.utcnow(),
            conviction = conviction,
        ))

    def _cleanup_history(self) -> None:
        """Elimina registros más viejos que el doble del cooldown."""
        cutoff = datetime.utcnow() - timedelta(
            hours=self._rule.cooldown_hours * 2
        )
        self._sent = [r for r in self._sent if r.sent_at > cutoff]

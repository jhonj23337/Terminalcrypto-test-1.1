"""
TerminalCrypto · backend/alerts/discord_alert.py

Envía alertas a Discord usando webhooks.
No requiere bot — solo un webhook URL del canal.

Cómo obtener el webhook URL:
    1. Abrir Discord → Servidor → canal de texto
    2. Configuración del canal → Integraciones → Webhooks
    3. Crear webhook → Copiar URL
    4. Pegar en .env como DISCORD_WEBHOOK_URL
"""

from __future__ import annotations

import logging
from typing import Optional

import httpx

from backend.alerts.formatter import AlertFormatter
from backend.services.asset_scanner import ScanResult

logger = logging.getLogger(__name__)


class DiscordAlerter:
    """
    Envía embeds de alerta a un canal de Discord via webhook.
    """

    def __init__(self, webhook_url: str) -> None:
        self._webhook = webhook_url
        self._enabled = bool(webhook_url)

        if not self._enabled:
            logger.warning("Discord webhook no configurado — alertas desactivadas")

    # ── API pública ──────────────────────────────

    def send_signal(self, result: ScanResult) -> bool:
        """Envía alerta de señal VMC como embed de Discord."""
        if not self._enabled:
            return False

        payload = AlertFormatter.discord(result)
        if not payload:
            return False

        return self._post_webhook(payload)

    def send_batch(self, results: list[ScanResult], max_alerts: int = 10) -> int:
        """Envía múltiples alertas. Retorna cantidad enviada."""
        if not self._enabled:
            return 0

        sent = 0
        sorted_results = sorted(
            results,
            key=lambda r: r.conviction.final_score,
            reverse=True
        )

        for result in sorted_results[:max_alerts]:
            if self.send_signal(result):
                sent += 1

        if sent > 0:
            self._send_summary_embed(len(results), sent)

        return sent

    def send_market_update(self, title: str, description: str, color: int = 0x3b82f6) -> bool:
        """Envía actualización general del mercado como embed."""
        if not self._enabled:
            return False

        payload = {
            "embeds": [{
                "title":       title,
                "description": description,
                "color":       color,
                "footer":      {"text": "TerminalCrypto • VMC Cipher B"},
            }]
        }
        return self._post_webhook(payload)

    def send_test(self) -> bool:
        """Envía mensaje de prueba."""
        return self.send_market_update(
            title       = "✅ TerminalCrypto conectado",
            description = "Las alertas del VMC Cipher B están activas.",
            color       = 0x22c55e,
        )

    # ── Internos ─────────────────────────────────

    def _post_webhook(self, payload: dict) -> bool:
        """POST al webhook de Discord."""
        try:
            with httpx.Client(timeout=15) as client:
                resp = client.post(
                    self._webhook,
                    json    = payload,
                    headers = {"Content-Type": "application/json"},
                )
                if resp.status_code in (200, 204):
                    logger.info("Discord: mensaje enviado OK")
                    return True
                else:
                    logger.error(
                        "Discord error %d: %s",
                        resp.status_code,
                        resp.text[:200]
                    )
                    return False
        except Exception as exc:
            logger.error("Discord excepción: %s", exc)
            return False

    def _send_summary_embed(self, total: int, sent: int) -> None:
        self.send_market_update(
            title       = "📋 Resumen del escaneo",
            description = f"Señales encontradas: **{total}**\nAlertas enviadas: **{sent}**",
            color       = 0x6b7280,
        )

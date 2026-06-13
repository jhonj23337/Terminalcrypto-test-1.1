"""
TerminalCrypto · backend/alerts/telegram_alert.py

Envía alertas a Telegram usando la API oficial del bot.

Configuración en .env:
    TELEGRAM_BOT_TOKEN=123456:ABCdef...
    TELEGRAM_CHAT_ID=-100123456789  (grupo) o 123456789 (usuario)

Cómo obtener el bot token:
    1. Hablar con @BotFather en Telegram
    2. /newbot → seguir instrucciones
    3. Copiar el token en .env

Cómo obtener el chat_id:
    1. Agregar el bot al grupo
    2. Enviar un mensaje en el grupo
    3. GET https://api.telegram.org/bot<TOKEN>/getUpdates
    4. Copiar el chat.id del resultado
"""

from __future__ import annotations

import asyncio
import logging
from typing import Optional

import httpx

from backend.alerts.formatter import AlertFormatter
from backend.services.asset_scanner import ScanResult

logger = logging.getLogger(__name__)

TELEGRAM_API = "https://api.telegram.org/bot{token}/{method}"


class TelegramAlerter:
    """
    Envía mensajes de alerta a un chat de Telegram.
    Soporta mensajes individuales y batches.
    """

    def __init__(self, bot_token: str, chat_id: str) -> None:
        self._token   = bot_token
        self._chat_id = chat_id
        self._enabled = bool(bot_token and chat_id)

        if not self._enabled:
            logger.warning("Telegram no configurado — alertas desactivadas")

    # ── API pública ──────────────────────────────

    def send_signal(self, result: ScanResult) -> bool:
        """
        Envía alerta de una señal VMC.
        Retorna True si se envió correctamente.
        """
        if not self._enabled:
            return False

        text = AlertFormatter.telegram(result)
        if not text:
            return False

        return self._send_message(text)

    def send_batch(self, results: list[ScanResult], max_alerts: int = 10) -> int:
        """
        Envía múltiples alertas. Retorna la cantidad enviada.
        Limita el envío para no spamear el canal.
        """
        if not self._enabled:
            return 0

        sent = 0
        # Priorizar por conviction descendente
        sorted_results = sorted(
            results,
            key=lambda r: r.conviction.final_score,
            reverse=True
        )

        for result in sorted_results[:max_alerts]:
            if self.send_signal(result):
                sent += 1

        if sent:
            self._send_summary(len(results), sent)

        return sent

    def send_market_update(self, message: str) -> bool:
        """Envía actualización general del mercado (dominancias, ciclo)."""
        if not self._enabled:
            return False
        formatted = f"📊 *Actualización de Mercado*\n\n{message}"
        return self._send_message(formatted)

    def send_test(self) -> bool:
        """Envía mensaje de prueba para verificar la configuración."""
        return self._send_message(
            "✅ *TerminalCrypto conectado*\n"
            "Las alertas del VMC Cipher B están activas\\."
        )

    # ── Internos ─────────────────────────────────

    def _send_message(self, text: str) -> bool:
        """Envía un mensaje de texto a Telegram."""
        url  = TELEGRAM_API.format(token=self._token, method="sendMessage")
        data = {
            "chat_id":    self._chat_id,
            "text":       text,
            "parse_mode": "MarkdownV2",
            "disable_web_page_preview": True,
        }
        try:
            with httpx.Client(timeout=15) as client:
                resp = client.post(url, json=data)
                if resp.status_code == 200:
                    logger.info("Telegram: mensaje enviado OK")
                    return True
                else:
                    logger.error(
                        "Telegram error %d: %s",
                        resp.status_code,
                        resp.text[:200]
                    )
                    return False
        except Exception as exc:
            logger.error("Telegram excepción: %s", exc)
            return False

    def _send_summary(self, total: int, sent: int) -> None:
        """Resumen del batch enviado."""
        self._send_message(
            f"📋 *Resumen del escaneo*\n"
            f"Señales encontradas: `{total}`\n"
            f"Alertas enviadas: `{sent}`"
        )

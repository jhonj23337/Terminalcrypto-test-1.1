"""
TerminalCrypto · backend/alerts/formatter.py

Formatea los mensajes de alerta para Telegram y Discord.
Un solo formateador, dos renderizados distintos:
  - Telegram: MarkdownV2
  - Discord:  Markdown estándar + embeds
"""

from __future__ import annotations

from datetime import datetime
from backend.services.asset_scanner import ScanResult


# Emojis por jerarquía
HIERARCHY_EMOJI = {
    "A+": "🟢", "A": "🔵", "B": "🟡", "C": "⚪"
}

# Emojis por tipo de señal
SIGNAL_EMOJI = {
    "buy": "📈", "sell": "📉"
}

# Emojis por divergencia
DIV_EMOJI = {
    "bullish":        "🐂",
    "bearish":        "🐻",
    "hidden_bullish": "👁️",
    "hidden_bearish": "👁️",
    "none":           "",
}


class AlertFormatter:
    """
    Genera el texto formateado para cada canal de alerta.
    """

    @staticmethod
    def telegram(result: ScanResult) -> str:
        """
        Formato MarkdownV2 para Telegram.
        Caracteres especiales escapados con \\
        """
        mtf   = result.mtf_result
        conv  = result.conviction
        sig   = mtf.daily
        asset = result.asset

        if not sig:
            return ""

        h_emoji  = HIERARCHY_EMOJI.get(mtf.hierarchy.value, "⚪")
        s_emoji  = SIGNAL_EMOJI.get(sig.signal_type.value, "")
        d_emoji  = DIV_EMOJI.get(sig.divergence.value, "")
        trending = "🔥 TRENDING" if conv.narrative_bonus > 3 else ""

        # Precio formateado
        price_str = f"${sig.price:.5f}" if sig.price < 1 else f"${sig.price:.2f}"

        # Barras de conviction (visual)
        bars = int(conv.final_score / 10)
        bar  = "█" * bars + "░" * (10 - bars)

        lines = [
            f"{h_emoji} *{asset.symbol}* — Jerarquía `{mtf.hierarchy.value}` {s_emoji}",
            f"",
            f"💯 Conviction: `{conv.final_score:.1f}/100`",
            f"`{bar}`",
            f"",
            f"📊 *Señal:* `{sig.signal_type.value.upper()}`",
            f"💰 *Precio:* `{price_str}`",
            f"⏱ *Temporalidades:* `{mtf.confirmed_timeframes}/3` \\(1D/1W/1M\\)",
        ]

        if sig.divergence.value != "none":
            lines.append(f"{d_emoji} *Divergencia:* `{sig.divergence.value}`")

        lines += [
            f"",
            f"📖 *Narrativa:* {asset.__class__.__name__ or 'N/A'} {trending}",
            f"🏆 *Rank CMC:* \\#{asset.rank}",
            f"",
            f"📐 *VMC:*  WT2=`{sig.wt2:.1f}`  MFI=`{sig.mfi:.1f}`",
            f"",
            f"🔍 *Score breakdown:*",
            f"  VMC=`{conv.vmc_base:.0f}` "
            f"Div=`+{conv.divergence_bonus:.0f}` "
            f"Vol=`+{conv.volume_bonus:.0f}` "
            f"OI=`+{conv.oi_bonus:.0f}`",
            f"  Fund=`+{conv.funding_bonus:.0f}` "
            f"Dom=`+{conv.dominance_bonus:.0f}` "
            f"Narr=`+{conv.narrative_bonus:.0f}`",
            f"",
            f"🕐 `{datetime.utcnow().strftime('%Y\\-%m\\-%d %H:%M')} UTC`",
            f"",
            f"⚠️ _No es asesoramiento financiero_",
        ]

        return "\n".join(lines)

    @staticmethod
    def discord(result: ScanResult) -> dict:
        """
        Formato Discord embed.
        Devuelve dict compatible con la API de webhooks de Discord.
        """
        mtf   = result.mtf_result
        conv  = result.conviction
        sig   = result.mtf_result.daily
        asset = result.asset

        if not sig:
            return {}

        h_emoji = HIERARCHY_EMOJI.get(mtf.hierarchy.value, "⚪")
        s_emoji = SIGNAL_EMOJI.get(sig.signal_type.value, "")
        color   = {
            "A+": 0x22c55e,   # verde
            "A":  0x3b82f6,   # azul
            "B":  0xf59e0b,   # naranja
            "C":  0x6b7280,   # gris
        }.get(mtf.hierarchy.value, 0x6b7280)

        price_str = f"${sig.price:.5f}" if sig.price < 1 else f"${sig.price:.2f}"
        bars  = int(conv.final_score / 10)
        bar   = "█" * bars + "░" * (10 - bars)

        fields = [
            {"name": "Señal",        "value": f"`{sig.signal_type.value.upper()}`",          "inline": True},
            {"name": "Precio",       "value": f"`{price_str}`",                               "inline": True},
            {"name": "Rank CMC",     "value": f"`#{asset.rank}`",                             "inline": True},
            {"name": "Conviction",   "value": f"`{conv.final_score:.1f}/100`\n`{bar}`",       "inline": False},
            {"name": "Temporalidades","value": f"`{mtf.confirmed_timeframes}/3` (1D/1W/1M)",  "inline": True},
            {"name": "WT2 / MFI",    "value": f"`{sig.wt2:.1f}` / `{sig.mfi:.1f}`",          "inline": True},
        ]

        if sig.divergence.value != "none":
            div_e = DIV_EMOJI.get(sig.divergence.value, "")
            fields.append({
                "name": "Divergencia",
                "value": f"{div_e} `{sig.divergence.value}`",
                "inline": True,
            })

        fields.append({
            "name": "Score breakdown",
            "value": (
                f"VMC=`{conv.vmc_base:.0f}` "
                f"Div=`+{conv.divergence_bonus:.0f}` "
                f"Vol=`+{conv.volume_bonus:.0f}` "
                f"OI=`+{conv.oi_bonus:.0f}` "
                f"Fund=`+{conv.funding_bonus:.0f}` "
                f"Dom=`+{conv.dominance_bonus:.0f}` "
                f"Narr=`+{conv.narrative_bonus:.0f}`"
            ),
            "inline": False,
        })

        return {
            "embeds": [{
                "title":       f"{h_emoji} {asset.symbol} — Jerarquía {mtf.hierarchy.value} {s_emoji}",
                "description": f"*Señal VMC Cipher B detectada*",
                "color":       color,
                "fields":      fields,
                "footer":      {
                    "text": f"TerminalCrypto • {datetime.utcnow().strftime('%Y-%m-%d %H:%M')} UTC • No es asesoramiento financiero"
                },
            }]
        }

    @staticmethod
    def simple_text(result: ScanResult) -> str:
        """
        Texto plano compacto para logs y notificaciones simples.
        """
        mtf  = result.mtf_result
        conv = result.conviction
        sig  = mtf.daily
        if not sig:
            return ""
        return (
            f"[{mtf.hierarchy.value}] {result.asset.symbol} | "
            f"{sig.signal_type.value.upper()} | "
            f"Conv: {conv.final_score:.1f} | "
            f"Rank: #{result.asset.rank} | "
            f"Price: {sig.price:.4f}"
        )

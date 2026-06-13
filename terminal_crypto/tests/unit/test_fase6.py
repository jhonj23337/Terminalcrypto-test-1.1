"""
TerminalCrypto · tests/unit/test_fase6.py
Tests unitarios del sistema de alertas (Fase 6).
"""

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../.."))

import pytest
from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch

from backend.alerts.alert_manager  import AlertManager, AlertRule, AlertChannel, AlertRecord
from backend.alerts.telegram_alert import TelegramAlerter
from backend.alerts.discord_alert  import DiscordAlerter
from backend.alerts.formatter      import AlertFormatter
from backend.services.asset_scanner import ScanResult
from analysis_engine.vmc_core_engine.models import (
    MultiTimeframeResult, SignalResult, SignalHierarchy,
    SignalType, DivergenceType, Timeframe
)
from analysis_engine.conviction_score.engine import ConvictionScoreResult
from backend.services.cmc_provider import CryptoAsset


# ── Fixtures ─────────────────────────────────

def make_signal(
    symbol: str = "SOL",
    hierarchy: str = "A+",
    conviction: float = 85.0,
    signal_type: str = "buy",
) -> ScanResult:
    """Construye un ScanResult de prueba."""
    h_map = {"A+": SignalHierarchy.A_PLUS, "A": SignalHierarchy.A,
             "B": SignalHierarchy.B, "C": SignalHierarchy.C}

    sig = SignalResult(
        symbol      = symbol,
        timeframe   = Timeframe.DAILY,
        signal_type = SignalType.BUY if signal_type == "buy" else SignalType.SELL,
        divergence  = DivergenceType.BULLISH,
        hierarchy   = h_map[hierarchy],
        conviction  = conviction,
        price       = 100.0,
        wt1         = -58.0,
        wt2         = -63.0,
        mfi         = 45.0,
        notes       = "Oversold extremo",
    )

    mtf = MultiTimeframeResult(
        symbol    = symbol,
        daily     = sig,
        hierarchy = h_map[hierarchy],
        conviction= conviction,
    )

    conv = ConvictionScoreResult(
        symbol           = symbol,
        final_score      = conviction,
        vmc_base         = conviction * 0.75,
        divergence_bonus = 5.0,
        volume_bonus     = 2.0,
        oi_bonus         = 3.0,
        funding_bonus    = 2.0,
        dominance_bonus  = 1.5,
        narrative_bonus  = 4.0,
    )

    asset = CryptoAsset(
        rank=4, symbol=symbol, name=symbol,
        market_cap=10_000_000_000, price=100.0, slug=symbol.lower()
    )

    return ScanResult(asset=asset, mtf_result=mtf, conviction=conv)


# ── AlertRule ────────────────────────────────

class TestAlertRule:

    def test_defaults_razonables(self):
        rule = AlertRule()
        assert rule.min_conviction    >= 50
        assert "A+" in rule.allowed_hierarchy
        assert rule.cooldown_hours    >= 1
        assert rule.max_alerts_per_scan >= 1

    def test_personalizable(self):
        rule = AlertRule(
            min_conviction    = 75.0,
            allowed_hierarchy = ["A+"],
            min_timeframes    = 3,
            max_alerts_per_scan = 3,
        )
        assert rule.min_conviction  == 75.0
        assert rule.allowed_hierarchy == ["A+"]
        assert rule.min_timeframes  == 3


# ── AlertManager filtros ─────────────────────

class TestAlertManagerFilters:

    def _manager(self, rule: AlertRule) -> AlertManager:
        return AlertManager(telegram=None, discord=None, rule=rule)

    def test_filtra_por_conviction_minima(self):
        mgr     = self._manager(AlertRule(min_conviction=80.0, allowed_hierarchy=["A+","A","B","C"], min_timeframes=1))
        results = [
            make_signal("SOL",  conviction=85.0),  # pasa
            make_signal("BTC",  conviction=75.0),  # no pasa
            make_signal("ETH",  conviction=90.0),  # pasa
        ]
        filtered = mgr._apply_rules(results)
        symbols  = [r.asset.symbol for r in filtered]
        assert "SOL" in symbols
        assert "ETH" in symbols
        assert "BTC" not in symbols

    def test_filtra_por_jerarquia(self):
        mgr = self._manager(AlertRule(
            min_conviction    = 0,
            allowed_hierarchy = ["A+"],
            min_timeframes    = 1,
        ))
        results = [
            make_signal("SOL", hierarchy="A+", conviction=85.0),
            make_signal("BTC", hierarchy="A",  conviction=85.0),
            make_signal("ETH", hierarchy="B",  conviction=85.0),
        ]
        filtered = mgr._apply_rules(results)
        assert len(filtered) == 1
        assert filtered[0].asset.symbol == "SOL"

    def test_respeta_max_alerts(self):
        mgr = self._manager(AlertRule(
            min_conviction      = 0,
            allowed_hierarchy   = ["A+","A","B","C"],
            min_timeframes      = 1,
            max_alerts_per_scan = 2,
        ))
        results = [make_signal(f"TOK{i}", conviction=float(80-i)) for i in range(5)]
        filtered = mgr._apply_rules(results)
        assert len(filtered) <= 2

    def test_ordena_por_conviction(self):
        mgr = self._manager(AlertRule(
            min_conviction    = 0,
            allowed_hierarchy = ["A+","A","B","C"],
            min_timeframes    = 1,
        ))
        results = [
            make_signal("LOW",  conviction=55.0),
            make_signal("HIGH", conviction=92.0),
            make_signal("MID",  conviction=73.0),
        ]
        filtered = mgr._apply_rules(results)
        convictions = [r.conviction.final_score for r in filtered]
        assert convictions == sorted(convictions, reverse=True)


# ── Anti-spam ────────────────────────────────

class TestAntiSpam:

    def test_cooldown_bloquea_reenvio(self):
        mgr = AlertManager(rule=AlertRule(cooldown_hours=6))
        mgr._register_sent("SOL", 85.0)
        assert mgr._is_on_cooldown("SOL") is True

    def test_cooldown_permite_despues_de_expiracion(self):
        mgr = AlertManager(rule=AlertRule(cooldown_hours=1))
        # Registrar como si fue hace 2 horas
        mgr._sent.append(AlertRecord(
            symbol="SOL", conviction=85.0,
            sent_at=datetime.utcnow() - timedelta(hours=2)
        ))
        assert mgr._is_on_cooldown("SOL") is False

    def test_cooldown_no_afecta_otro_simbolo(self):
        mgr = AlertManager(rule=AlertRule(cooldown_hours=6))
        mgr._register_sent("SOL", 85.0)
        assert mgr._is_on_cooldown("ETH") is False

    def test_cleanup_elimina_registros_viejos(self):
        mgr = AlertManager(rule=AlertRule(cooldown_hours=1))
        mgr._sent.append(AlertRecord(
            symbol="OLD", conviction=70.0,
            sent_at=datetime.utcnow() - timedelta(hours=10)
        ))
        mgr._sent.append(AlertRecord(
            symbol="NEW", conviction=80.0,
            sent_at=datetime.utcnow()
        ))
        mgr._cleanup_history()
        symbols = [r.symbol for r in mgr._sent]
        assert "OLD" not in symbols
        assert "NEW" in symbols


# ── Formatter ────────────────────────────────

class TestAlertFormatter:

    def test_telegram_format_contiene_campos_clave(self):
        result = make_signal("SOL", hierarchy="A+", conviction=87.5)
        text   = AlertFormatter.telegram(result)
        assert "SOL"  in text
        assert "A+"   in text
        assert "87.5" in text
        assert "BUY"  in text

    def test_discord_format_tiene_embeds(self):
        result  = make_signal("ETH", hierarchy="A", conviction=72.0)
        payload = AlertFormatter.discord(result)
        assert "embeds" in payload
        assert len(payload["embeds"]) == 1
        embed = payload["embeds"][0]
        assert "ETH"  in embed["title"]
        assert "fields" in embed

    def test_discord_color_por_jerarquia(self):
        r_aplus = make_signal("X", hierarchy="A+", conviction=90.0)
        r_b     = make_signal("Y", hierarchy="B",  conviction=55.0)
        p_aplus = AlertFormatter.discord(r_aplus)
        p_b     = AlertFormatter.discord(r_b)
        # A+ es verde (0x22c55e), B es naranja (0xf59e0b)
        assert p_aplus["embeds"][0]["color"] == 0x22c55e
        assert p_b["embeds"][0]["color"]     == 0xf59e0b

    def test_simple_text_formato(self):
        result = make_signal("BTC", hierarchy="A+", conviction=95.0)
        text   = AlertFormatter.simple_text(result)
        assert "BTC"  in text
        assert "A+"   in text
        assert "95.0" in text

    def test_telegram_sin_senal_retorna_vacio(self):
        result   = make_signal("XYZ")
        result.mtf_result.daily = None
        text = AlertFormatter.telegram(result)
        assert text == ""


# ── Alerters desactivados sin config ─────────

class TestAlertersDesactivados:

    def test_telegram_no_envia_sin_token(self):
        tg     = TelegramAlerter("", "")
        result = make_signal("SOL")
        ok     = tg.send_signal(result)
        assert ok is False

    def test_discord_no_envia_sin_webhook(self):
        dc     = DiscordAlerter("")
        result = make_signal("SOL")
        ok     = dc.send_signal(result)
        assert ok is False

    def test_manager_sin_canales_retorna_cero(self):
        mgr    = AlertManager(telegram=None, discord=None)
        result = make_signal("SOL", conviction=90.0)
        metrics = mgr.process_scan_results([result])
        assert metrics["sent_telegram"] == 0
        assert metrics["sent_discord"]  == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])

"""
TerminalCrypto · backend/services/signal_store.py

Store en memoria de las señales detectadas.
Actúa como caché entre el scanner y la API.
En producción se reemplaza por PostgreSQL + TimescaleDB.
Diseñado con la misma interfaz para facilitar la migración.
"""

from __future__ import annotations

import logging
from datetime import datetime
from threading import Lock
from typing import Optional

from backend.services.asset_scanner import ScanResult

logger = logging.getLogger(__name__)


class SignalStore:
    """
    Almacén en memoria de señales activas.
    Thread-safe para uso concurrente con el scheduler.
    """

    def __init__(self) -> None:
        self._signals:   list[ScanResult] = []
        self._last_scan: Optional[datetime] = None
        self._lock       = Lock()

    def update(self, results: list[ScanResult]) -> None:
        """Reemplaza todas las señales activas con los nuevos resultados."""
        with self._lock:
            self._signals   = results
            self._last_scan = datetime.utcnow()
        logger.info("SignalStore actualizado: %d señales", len(results))

    def get_all(self) -> list[ScanResult]:
        with self._lock:
            return list(self._signals)

    def get_by_hierarchy(self, hierarchy: str) -> list[ScanResult]:
        with self._lock:
            return [
                s for s in self._signals
                if s.mtf_result.hierarchy.value == hierarchy
            ]

    def get_top_n(self, n: int = 20) -> list[ScanResult]:
        with self._lock:
            return sorted(
                self._signals,
                key=lambda s: s.conviction.final_score,
                reverse=True
            )[:n]

    def get_by_symbol(self, symbol: str) -> Optional[ScanResult]:
        with self._lock:
            for s in self._signals:
                if s.asset.symbol.upper() == symbol.upper():
                    return s
        return None

    def get_by_rank_range(self, start: int, end: int) -> list[ScanResult]:
        with self._lock:
            return [
                s for s in self._signals
                if start <= s.asset.rank <= end
            ]

    def get_top_200(self) -> list[ScanResult]:
        return self.get_by_rank_range(1, 200)

    def get_emerging(self) -> list[ScanResult]:
        return self.get_by_rank_range(201, 1000)

    @property
    def last_scan(self) -> Optional[datetime]:
        return self._last_scan

    @property
    def count(self) -> int:
        with self._lock:
            return len(self._signals)

    def summary(self) -> dict:
        with self._lock:
            total = len(self._signals)
            return {
                "total":  total,
                "A+":     sum(1 for s in self._signals if s.mtf_result.hierarchy.value == "A+"),
                "A":      sum(1 for s in self._signals if s.mtf_result.hierarchy.value == "A"),
                "B":      sum(1 for s in self._signals if s.mtf_result.hierarchy.value == "B"),
                "C":      sum(1 for s in self._signals if s.mtf_result.hierarchy.value == "C"),
                "last_scan": self._last_scan,
            }

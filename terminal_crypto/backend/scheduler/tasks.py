"""
TerminalCrypto · backend/scheduler/tasks.py
Tareas del scheduler — ejecutan escaneos automáticos en background.
Usa threading simple (sin Celery) para ejecución inmediata desde GitHub.
En producción se migra a Celery + Redis con la misma interfaz.
"""

from __future__ import annotations

import logging
import threading
import time
from datetime import datetime
from typing import Callable, Optional

logger = logging.getLogger(__name__)


class SchedulerTask:
    """Una tarea programada con intervalo fijo."""

    def __init__(
        self,
        name:     str,
        fn:       Callable,
        interval: int,       # segundos
    ) -> None:
        self.name     = name
        self.fn       = fn
        self.interval = interval
        self.last_run: Optional[datetime] = None
        self.running  = False
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if self.running:
            return
        self.running  = True
        self._thread  = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        logger.info("Scheduler iniciado: %s (cada %ds)", self.name, self.interval)

    def stop(self) -> None:
        self.running = False
        logger.info("Scheduler detenido: %s", self.name)

    def _loop(self) -> None:
        # Ejecutar inmediatamente al iniciar
        self._run_safe()
        while self.running:
            time.sleep(self.interval)
            if self.running:
                self._run_safe()

    def _run_safe(self) -> None:
        try:
            logger.info("Ejecutando tarea: %s", self.name)
            self.fn()
            self.last_run = datetime.utcnow()
            logger.info("Tarea completada: %s", self.name)
        except Exception as exc:
            logger.error("Error en tarea %s: %s", self.name, exc)


class ScanScheduler:
    """
    Orquesta todos los schedulers del sistema.

    Tareas:
      - scan_top200:    cada 4h
      - scan_emerging:  cada 8h
      - update_context: cada 30min
    """

    def __init__(self) -> None:
        self._tasks: list[SchedulerTask] = []

    def register(self, name: str, fn: Callable, interval: int) -> None:
        task = SchedulerTask(name, fn, interval)
        self._tasks.append(task)

    def start_all(self) -> None:
        for task in self._tasks:
            task.start()
        logger.info("Scheduler iniciado con %d tareas", len(self._tasks))

    def stop_all(self) -> None:
        for task in self._tasks:
            task.stop()

    def status(self) -> list[dict]:
        return [
            {
                "name":     t.name,
                "interval": t.interval,
                "last_run": t.last_run.isoformat() if t.last_run else None,
                "running":  t.running,
            }
            for t in self._tasks
        ]

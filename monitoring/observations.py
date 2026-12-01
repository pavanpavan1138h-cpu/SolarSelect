"""Bounded local SQLite observation store, separate from model/MLflow databases.

Only validated model features, server receipt time and an explicit traffic mode
are retained. No request body, headers, identity, request ID or secrets are saved.
"""
import json
import logging
import sqlite3
import time
from contextlib import closing
from pathlib import Path

import pandas as pd

from app.backend.contracts import HistoricalFeatures
from app.backend.model_loaders.verified_registry import INTEGER_FEATURES
from monitoring.metrics import REGISTRY

MODES = ("LIVE", "HISTORICAL_OFFLINE", "SIMULATED")
WINDOW_DAYS = 7
WINDOW_ROWS = 2000
RETENTION_DAYS = 30
MAX_STORED_ROWS = 20000
logger = logging.getLogger("solarselect.observations")


class ObservationStore:
    def __init__(self, path):
        self.path = Path(path)

    @staticmethod
    def _trim(connection, now):
        connection.execute("DELETE FROM observations WHERE recorded_at < ?", (now - RETENTION_DAYS * 86400,))
        connection.execute("DELETE FROM observations WHERE id NOT IN "
                           "(SELECT id FROM observations ORDER BY id DESC LIMIT ?)", (MAX_STORED_ROWS,))

    def append(self, rows, mode, *, now=None):
        if mode not in MODES:
            raise ValueError("Unknown observation mode")
        now = time.time() if now is None else now
        names = list(HistoricalFeatures.model_fields)
        payloads = []
        for row in rows:
            # Defense in depth for non-HTTP callers. Integer values are never truncated.
            values = HistoricalFeatures.model_validate(row).model_dump()
            values = {n: int(values[n]) if n in INTEGER_FEATURES else float(values[n]) for n in names}
            payloads.append((now, mode, json.dumps(values, separators=(",", ":"), allow_nan=False)))
        if not payloads:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=0.05)) as connection, connection:
            connection.execute("PRAGMA secure_delete=ON")
            connection.execute("CREATE TABLE IF NOT EXISTS observations "
                               "(id INTEGER PRIMARY KEY, recorded_at REAL NOT NULL, mode TEXT NOT NULL, features TEXT NOT NULL)")
            connection.execute("CREATE INDEX IF NOT EXISTS observations_mode_time ON observations(mode, recorded_at)")
            connection.executemany("INSERT INTO observations(recorded_at, mode, features) VALUES(?,?,?)", payloads)
            self._trim(connection, now)
        self.path.chmod(0o600)

    def current(self, mode, *, now=None):
        if mode not in MODES:
            raise ValueError("Unknown observation mode")
        now = time.time() if now is None else now
        records = []
        if self.path.exists():
            with closing(sqlite3.connect(self.path, timeout=0.05)) as connection, connection:
                connection.execute("PRAGMA secure_delete=ON")
                self._trim(connection, now)
                records = connection.execute(
                    "SELECT recorded_at, features FROM observations WHERE mode=? AND recorded_at>=? "
                    "AND recorded_at<=? ORDER BY recorded_at DESC, id DESC LIMIT ?",
                    (mode, now - WINDOW_DAYS * 86400, now, WINDOW_ROWS)).fetchall()
        frame = pd.DataFrame([json.loads(r[1]) for r in reversed(records)], columns=list(HistoricalFeatures.model_fields))
        provenance = {"label": f"Persisted {mode} successful inference inputs", "kind": "recorded_inference",
            "mode": mode, "storage": "local SQLite", "window_days": WINDOW_DAYS, "maximum_window_rows": WINDOW_ROWS,
            "retention_days": RETENTION_DAYS, "maximum_stored_rows": MAX_STORED_ROWS,
            "rows": len(frame), "first_receipt_timestamp": min((r[0] for r in records), default=None),
            "last_receipt_timestamp": max((r[0] for r in records), default=None),
            "production_verified": False,
            "note": "LIVE is operator-declared traffic classification, not independent certification of production origin. Simulated and historical rows are never pooled with LIVE."}
        return frame, provenance

    def counts(self):
        return {mode: len(self.current(mode)[0]) for mode in MODES}


def record_success(request, rows):
    """Best effort after all predictions succeeded. Clients can downgrade, never promote, mode."""
    try:
        configured = request.app.state.settings.observation_mode
        requested = request.headers.get("X-SolarSelect-Observation-Mode", "").upper()
        mode = requested if requested in ("SIMULATED", "HISTORICAL_OFFLINE") else configured
        request.app.state.observation_store.append([r.features.model_dump() for r in rows], mode)
        REGISTRY.inc("solarselect_observations_recorded_total", len(rows), mode=mode)
    except Exception as exc:
        REGISTRY.inc("solarselect_observation_failures_total")
        logger.warning(json.dumps({"event": "observation_write_failed", "exception_type": type(exc).__name__}))

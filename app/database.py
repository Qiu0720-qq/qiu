from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from threading import Lock
from typing import Any

from app.config import DeviceConfig
from app.schemas import SystemLogEntry, UnifiedObservation


class Database:
    def __init__(self, sqlite_path: Path) -> None:
        sqlite_path.parent.mkdir(parents=True, exist_ok=True)
        self.path = sqlite_path
        self._lock = Lock()
        self.connection = sqlite3.connect(self.path, check_same_thread=False)
        self.connection.row_factory = sqlite3.Row

    def initialize(self) -> None:
        with self._lock:
            self.connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS devices (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    type TEXT NOT NULL,
                    protocol TEXT NOT NULL,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    online INTEGER NOT NULL DEFAULT 0,
                    ip TEXT,
                    port INTEGER,
                    last_seen TEXT,
                    last_error TEXT,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS observations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    device_id TEXT NOT NULL,
                    source TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    raw_message TEXT,
                    parsed_data TEXT,
                    status TEXT,
                    seq_no INTEGER,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS system_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    level TEXT NOT NULL,
                    device_id TEXT,
                    message TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_observations_device_ts
                ON observations(device_id, timestamp DESC);

                CREATE INDEX IF NOT EXISTS idx_observations_source_ts
                ON observations(source, timestamp DESC);

                CREATE INDEX IF NOT EXISTS idx_system_logs_ts
                ON system_logs(timestamp DESC);
                """
            )
            self.connection.commit()

    def close(self) -> None:
        with self._lock:
            self.connection.close()

    def upsert_device(self, device: DeviceConfig, online: bool = False, last_error: str | None = None) -> None:
        with self._lock:
            self.connection.execute(
                """
                INSERT INTO devices (id, name, type, protocol, enabled, online, ip, port, last_error)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name = excluded.name,
                    type = excluded.type,
                    protocol = excluded.protocol,
                    enabled = excluded.enabled,
                    online = excluded.online,
                    ip = excluded.ip,
                    port = excluded.port,
                    last_error = excluded.last_error,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (
                    device.id,
                    device.name,
                    device.type,
                    device.protocol,
                    int(device.enabled),
                    int(online),
                    device.ip,
                    device.port,
                    last_error,
                ),
            )
            self.connection.commit()

    def update_device_runtime_status(
        self,
        device_id: str,
        online: bool,
        last_seen: str | None = None,
        last_error: str | None = None,
    ) -> None:
        with self._lock:
            self.connection.execute(
                """
                UPDATE devices
                SET online = ?,
                    last_seen = COALESCE(?, last_seen),
                    last_error = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (int(online), last_seen, last_error, device_id),
            )
            self.connection.commit()

    def get_devices(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self.connection.execute("SELECT * FROM devices ORDER BY type, id").fetchall()
        return [dict(row) for row in rows]

    def get_device(self, device_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self.connection.execute(
                "SELECT * FROM devices WHERE id = ?",
                (device_id,),
            ).fetchone()
        return dict(row) if row else None

    def insert_observation(self, observation: UnifiedObservation) -> int:
        payload = observation.model_dump()
        parsed_data = json.dumps(payload["parsed_data"], ensure_ascii=False)
        with self._lock:
            cursor = self.connection.execute(
                """
                INSERT INTO observations (
                    device_id, source, timestamp, raw_message, parsed_data, status, seq_no
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    payload["device_id"],
                    payload["source"],
                    payload["timestamp"],
                    payload["raw_message"],
                    parsed_data,
                    payload["status"],
                    payload["seq_no"],
                ),
            )
            self.connection.commit()
            return int(cursor.lastrowid)

    def list_observations(
        self,
        device_id: str | None = None,
        source: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        query = "SELECT * FROM observations WHERE 1 = 1"
        params: list[Any] = []
        if device_id:
            query += " AND device_id = ?"
            params.append(device_id)
        if source:
            query += " AND source = ?"
            params.append(source)
        query += " ORDER BY timestamp DESC LIMIT ?"
        params.append(limit)
        with self._lock:
            rows = self.connection.execute(query, params).fetchall()
        return [self._observation_row_to_dict(row) for row in rows]

    def get_latest_observation(self, source: str | None = None) -> dict[str, Any] | None:
        query = "SELECT * FROM observations"
        params: list[Any] = []
        if source:
            query += " WHERE source = ?"
            params.append(source)
        query += " ORDER BY timestamp DESC LIMIT 1"
        with self._lock:
            row = self.connection.execute(query, params).fetchone()
        return self._observation_row_to_dict(row) if row else None

    def insert_system_log(self, entry: SystemLogEntry) -> int:
        payload = entry.model_dump()
        with self._lock:
            cursor = self.connection.execute(
                """
                INSERT INTO system_logs (timestamp, level, device_id, message)
                VALUES (?, ?, ?, ?)
                """,
                (
                    payload["timestamp"],
                    payload["level"],
                    payload["device_id"],
                    payload["message"],
                ),
            )
            self.connection.commit()
            return int(cursor.lastrowid)

    def list_system_logs(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            rows = self.connection.execute(
                "SELECT * FROM system_logs ORDER BY timestamp DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def count_observations(self) -> int:
        with self._lock:
            row = self.connection.execute("SELECT COUNT(*) AS count FROM observations").fetchone()
        return int(row["count"]) if row else 0

    @staticmethod
    def _observation_row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        data = dict(row)
        data["parsed_data"] = json.loads(data["parsed_data"] or "{}")
        return data


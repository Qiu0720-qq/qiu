from __future__ import annotations

import asyncio
import logging
from collections import deque
from pathlib import Path
from typing import Awaitable, Callable

from app.config import AppConfig
from app.database import Database
from app.schemas import SystemLogEntry
from app.utils.time import utc_now_iso


def setup_logging(project_root: Path, settings: AppConfig) -> logging.Logger:
    log_path = project_root / settings.logging.file
    log_path.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("rtk_server")
    logger.setLevel(getattr(logging, settings.logging.level.upper(), logging.INFO))
    logger.handlers.clear()

    formatter = logging.Formatter(
        fmt="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)

    logger.propagate = False
    return logger


class LogService:
    def __init__(self, logger: logging.Logger, database: Database) -> None:
        self.logger = logger
        self.database = database
        self._recent_logs: deque[dict[str, str | int | None]] = deque(maxlen=100)
        self._mark_dirty: Callable[[], Awaitable[None]] | None = None

    def bind_dirty_callback(self, callback: Callable[[], Awaitable[None]]) -> None:
        self._mark_dirty = callback

    def record(self, level: str, message: str, device_id: str | None = None) -> None:
        upper_level = level.upper()
        level_no = getattr(logging, upper_level, logging.INFO)
        prefix = f"[{device_id}] " if device_id else ""
        self.logger.log(level_no, "%s%s", prefix, message)
        entry = SystemLogEntry(
            timestamp=utc_now_iso(),
            level=upper_level,
            device_id=device_id,
            message=message,
        )
        entry_id = self.database.insert_system_log(entry)
        payload = entry.model_dump()
        payload["id"] = entry_id
        self._recent_logs.appendleft(payload)
        if self._mark_dirty:
            try:
                loop = asyncio.get_running_loop()
                loop.create_task(self._mark_dirty())
            except RuntimeError:
                pass

    def recent(self, limit: int = 20) -> list[dict[str, str | int | None]]:
        return list(self._recent_logs)[:limit]


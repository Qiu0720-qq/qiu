from __future__ import annotations

import json
from pathlib import Path

from app.config import AppConfig
from app.schemas import UnifiedObservation


class StorageService:
    def __init__(self, project_root: Path, settings: AppConfig) -> None:
        self.project_root = project_root
        self.settings = settings
        self.raw_root = self.project_root / "raw"
        self.parsed_root = self.project_root / "data" / "parsed"
        self.raw_root.mkdir(parents=True, exist_ok=True)
        self.parsed_root.mkdir(parents=True, exist_ok=True)

    def update_settings(self, settings: AppConfig) -> None:
        self.settings = settings

    def save_raw_message(self, device_id: str, timestamp: str, message: str) -> None:
        if not self.settings.storage.save_raw_messages:
            return
        day = timestamp[:10]
        target_dir = self.raw_root / day
        target_dir.mkdir(parents=True, exist_ok=True)
        with (target_dir / f"{device_id}.log").open("a", encoding="utf-8") as file:
            file.write(f"{timestamp} {message.rstrip()}\n")

    def save_parsed_observation(self, observation: UnifiedObservation) -> None:
        if not self.settings.storage.save_parsed_messages:
            return
        day = observation.timestamp[:10]
        target_dir = self.parsed_root / day
        target_dir.mkdir(parents=True, exist_ok=True)
        with (target_dir / f"{observation.device_id}.jsonl").open("a", encoding="utf-8") as file:
            file.write(json.dumps(observation.model_dump(), ensure_ascii=False) + "\n")

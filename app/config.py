from __future__ import annotations

from pathlib import Path
from threading import Lock
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field


class ServerConfig(BaseModel):
    host: str = "0.0.0.0"
    port: int = 8000


class DatabaseConfig(BaseModel):
    sqlite_path: str = "data/app.db"


class LoggingConfig(BaseModel):
    level: str = "INFO"
    file: str = "logs/app.log"


class WebSocketConfig(BaseModel):
    enabled: bool = True


class StorageConfig(BaseModel):
    save_raw_messages: bool = True
    save_parsed_messages: bool = True


class DeviceConfig(BaseModel):
    id: str
    name: str
    type: Literal["rtk", "total_station"]
    enabled: bool = True
    protocol: str
    auto_connect: bool = True
    mode: str = "tcp_client"
    ip: str = ""
    port: int = 0
    com_port: str | None = None
    baudrate: int = 115200
    bt_mac: str | None = None
    auth_required: bool = False
    reconnect_interval: float = 5.0
    timeout: float = 10.0
    command_timeout: float = 5.0
    buffer_size: int = 4096
    receive_encoding: str = "utf-8"
    line_ending: str = "\r\n"
    hex_dump: bool = True
    startup_commands: list[str] = Field(default_factory=list)
    parse_rules: dict[str, Any] = Field(default_factory=dict)


class AppConfig(BaseModel):
    server: ServerConfig = Field(default_factory=ServerConfig)
    database: DatabaseConfig = Field(default_factory=DatabaseConfig)
    logging: LoggingConfig = Field(default_factory=LoggingConfig)
    devices: list[DeviceConfig] = Field(default_factory=list)
    websocket: WebSocketConfig = Field(default_factory=WebSocketConfig)
    storage: StorageConfig = Field(default_factory=StorageConfig)


class ConfigManager:
    def __init__(self, config_path: Path, deployment_root: Path, bundle_root: Path) -> None:
        self.config_path = config_path
        self.deployment_root = deployment_root
        self.bundle_root = bundle_root
        self._lock = Lock()
        self.settings = self._load()

    def _load(self) -> AppConfig:
        if not self.config_path.exists():
            raise FileNotFoundError(f"Configuration file not found: {self.config_path}")
        with self.config_path.open("r", encoding="utf-8") as file:
            payload = yaml.safe_load(file) or {}
        return AppConfig.model_validate(payload)

    def reload(self) -> AppConfig:
        with self._lock:
            self.settings = self._load()
            return self.settings

    def get(self) -> AppConfig:
        with self._lock:
            return self.settings

    def resolve_path(self, relative_or_absolute: str) -> Path:
        candidate = Path(relative_or_absolute)
        if candidate.is_absolute():
            return candidate
        return (self.deployment_root / candidate).resolve()


def default_config_path(project_root: Path) -> Path:
    config_path = project_root / "config.yaml"
    if config_path.exists():
        return config_path
    example_path = project_root / "config.yaml.example"
    if example_path.exists():
        return example_path
    return config_path

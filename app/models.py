from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from app.config import DeviceConfig

if TYPE_CHECKING:
    from app.config import ConfigManager
    from app.database import Database
    from app.services.broadcaster import Broadcaster
    from app.services.device_manager import DeviceManager
    from app.services.log_service import LogService
    from app.services.storage import StorageService


@dataclass
class DeviceRuntimeState:
    config: DeviceConfig
    task: asyncio.Task[Any] | None = None
    adapter: Any | None = None
    online: bool = False
    connection_state: str = "disconnected"
    data_link_status: str = "disconnected"
    transport_status: str | None = None
    protocol_status: str | None = None
    auth_status: str = "not_started"
    auth_message: str | None = None
    last_seen: str | None = None
    last_error: str | None = None
    last_command_sent: str | None = None
    last_response_ascii: str | None = None
    last_response_hex: str | None = None
    last_rc: int | None = None
    last_rc_message: str | None = None
    tracking_status: str | None = None
    atr_status: str | None = None
    power_search_status: str | None = None
    ps_window_status: str | None = None
    reconnect_attempts: int = 0
    latest_observation: dict[str, Any] | None = None
    latest_position: dict[str, Any] | None = None


@dataclass
class AppServices:
    config_manager: "ConfigManager"
    database: "Database"
    log_service: "LogService"
    storage_service: "StorageService"
    device_manager: "DeviceManager"
    broadcaster: "Broadcaster"

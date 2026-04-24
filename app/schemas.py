from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class APIResponse(BaseModel):
    success: bool = True
    message: str = "ok"
    data: Any = None


class UnifiedObservation(BaseModel):
    id: int | None = None
    device_id: str
    source: str
    timestamp: str
    raw_message: str
    parsed_data: dict[str, Any] = Field(default_factory=dict)
    status: str = "ok"
    seq_no: int = 0


class PositionSolution(BaseModel):
    timestamp: str
    source: str
    x: float | None = None
    y: float | None = None
    z: float | None = None
    latitude: float | None = None
    longitude: float | None = None
    height: float | None = None
    quality: str | int | None = None
    remark: str | None = None


class SystemLogEntry(BaseModel):
    id: int | None = None
    timestamp: str
    level: str
    device_id: str | None = None
    message: str


class DeviceSnapshot(BaseModel):
    id: str
    name: str
    type: str
    protocol: str
    enabled: bool
    online: bool
    connection_state: str | None = None
    data_link_status: str | None = None
    transport_status: str | None = None
    protocol_status: str | None = None
    auth_status: str | None = None
    auth_message: str | None = None
    ip: str = ""
    port: int = 0
    com_port: str | None = None
    baudrate: int | None = None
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
    latest_observation: dict[str, Any] | None = None
    latest_position: dict[str, Any] | None = None

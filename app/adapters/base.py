from __future__ import annotations

import asyncio
from abc import ABC, abstractmethod
from typing import Awaitable, Callable

from app.config import DeviceConfig
from app.schemas import PositionSolution, UnifiedObservation
from app.utils.time import utc_now_iso

ObservationCallback = Callable[[UnifiedObservation, PositionSolution | None], Awaitable[None]]
StatusCallback = Callable[[str, bool, str | None, str | None, str | None, str | None, str | None], Awaitable[None]]
LogCallback = Callable[[str, str, str | None], Awaitable[None]]


class BaseDeviceAdapter(ABC):
    source = "unknown"

    def __init__(
        self,
        device: DeviceConfig,
        observation_callback: ObservationCallback,
        status_callback: StatusCallback,
        log_callback: LogCallback,
    ) -> None:
        self.device = device
        self._observation_callback = observation_callback
        self._status_callback = status_callback
        self._log_callback = log_callback
        self._stop_event = asyncio.Event()
        self._seq_no = 0

    @abstractmethod
    async def run(self) -> None:
        """Run the adapter until it is stopped."""

    async def stop(self) -> None:
        self._stop_event.set()

    async def emit_status(
        self,
        online: bool,
        message: str | None = None,
        last_error: str | None = None,
        connection_state: str | None = None,
        auth_status: str | None = None,
        auth_message: str | None = None,
    ) -> None:
        await self._status_callback(
            self.device.id,
            online,
            message,
            last_error,
            connection_state,
            auth_status,
            auth_message,
        )

    async def emit_observation(
        self,
        raw_message: str,
        parsed_data: dict,
        status: str = "ok",
        timestamp: str | None = None,
    ) -> UnifiedObservation:
        observation = UnifiedObservation(
            device_id=self.device.id,
            source=self.source,
            timestamp=timestamp or utc_now_iso(),
            raw_message=raw_message.rstrip("\r\n"),
            parsed_data=parsed_data,
            status=status,
            seq_no=self.next_seq_no(),
        )
        await self._observation_callback(observation, self.build_position(parsed_data, observation.timestamp))
        return observation

    async def log(self, level: str, message: str) -> None:
        await self._log_callback(level, message, self.device.id)

    def next_seq_no(self) -> int:
        self._seq_no += 1
        return self._seq_no

    def build_position(self, parsed_data: dict, timestamp: str) -> PositionSolution | None:
        if self.source == "rtk":
            latitude = parsed_data.get("latitude")
            longitude = parsed_data.get("longitude")
            height = parsed_data.get("ellipsoidal_height", parsed_data.get("altitude"))
            if latitude is None or longitude is None:
                return None
            return PositionSolution(
                timestamp=timestamp,
                source=self.source,
                latitude=latitude,
                longitude=longitude,
                height=height,
                quality=parsed_data.get("fix_type", parsed_data.get("quality")),
                remark=f"satellites={parsed_data.get('num_satellites')}",
            )
        target_x = parsed_data.get("target_x")
        target_y = parsed_data.get("target_y")
        target_z = parsed_data.get("target_z")
        if target_x is None or target_y is None:
            return None
        return PositionSolution(
            timestamp=timestamp,
            source=self.source,
            x=target_x,
            y=target_y,
            z=target_z,
            quality=parsed_data.get("quality", "measured"),
            remark=parsed_data.get("target_id"),
        )

    async def sleep_or_stop(self, seconds: float) -> None:
        try:
            await asyncio.wait_for(self._stop_event.wait(), timeout=seconds)
        except asyncio.TimeoutError:
            return

    @property
    def stopped(self) -> bool:
        return self._stop_event.is_set()

from __future__ import annotations

import asyncio
from typing import Any

from app.adapters.base import BaseDeviceAdapter


class BaseTotalStationAdapter(BaseDeviceAdapter):
    source = "total_station"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._writer: asyncio.StreamWriter | None = None
        self._write_lock = asyncio.Lock()
        self._response_waiter: asyncio.Future[dict[str, Any]] | None = None
        self._last_command_sent: str | None = None
        self._last_response: dict[str, Any] | None = None

    def line_ending_bytes(self) -> bytes:
        return self.device.line_ending.encode("ascii", errors="ignore") or b"\r\n"

    async def stop(self) -> None:
        await super().stop()
        if self._writer and not self._writer.is_closing():
            self._writer.close()

    async def send_raw_bytes(self, data: bytes) -> dict[str, Any]:
        if self._writer is None or self._writer.is_closing():
            raise RuntimeError("Total station TCP connection is not established")
        async with self._write_lock:
            self._writer.write(data)
            await self._writer.drain()
        self._last_command_sent = data.decode("ascii", errors="ignore").rstrip("\r\n")
        await self.log("INFO", f"command sent: ascii={self._last_command_sent!r} hex={data.hex(' ').upper()}")
        return {
            "status": "sent",
            "command": self._last_command_sent,
            "hex": data.hex(" ").upper(),
        }

    async def send_command(self, command: str) -> dict[str, Any]:
        data = command.encode("ascii")
        if not data.endswith(self.line_ending_bytes()):
            data += self.line_ending_bytes()
        return await self.send_raw_bytes(data)

    async def query(self, command: str, timeout: float | None = None) -> dict[str, Any]:
        if self._response_waiter and not self._response_waiter.done():
            raise RuntimeError("Another total station query is already in progress")
        loop = asyncio.get_running_loop()
        self._response_waiter = loop.create_future()
        try:
            await self.send_command(command)
        except Exception:
            self._response_waiter = None
            raise
        wait_timeout = timeout if timeout is not None else self.device.command_timeout
        try:
            return await asyncio.wait_for(self._response_waiter, timeout=wait_timeout)
        finally:
            if self._response_waiter and self._response_waiter.done():
                self._response_waiter = None

    async def future_power_search_start(self) -> dict[str, Any]:
        raise NotImplementedError

    async def future_power_search_stop(self) -> dict[str, Any]:
        raise NotImplementedError

    async def future_atr_start(self) -> dict[str, Any]:
        raise NotImplementedError

    async def future_atr_stop(self) -> dict[str, Any]:
        raise NotImplementedError

    async def future_lock_target(self) -> dict[str, Any]:
        raise NotImplementedError

    async def future_measure_angle_distance(self) -> dict[str, Any]:
        raise NotImplementedError

    def resolve_pending_query(self, response: dict[str, Any]) -> None:
        self._last_response = response
        waiter = self._response_waiter
        if waiter and not waiter.done():
            waiter.set_result(response)

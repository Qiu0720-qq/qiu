from __future__ import annotations

import asyncio
from contextlib import suppress
from typing import Any, Callable

from fastapi import WebSocket

from app.utils.time import utc_now_iso


class Broadcaster:
    def __init__(self, snapshot_provider: Callable[[], dict[str, Any]], enabled: bool = True) -> None:
        self.snapshot_provider = snapshot_provider
        self.enabled = enabled
        self.connections: set[WebSocket] = set()
        self._dirty = asyncio.Event()
        self._pump_task: asyncio.Task[Any] | None = None
        self._lock = asyncio.Lock()

    async def start(self) -> None:
        if not self.enabled or self._pump_task:
            return
        self._pump_task = asyncio.create_task(self._pump(), name="broadcaster-pump")

    async def stop(self) -> None:
        if self._pump_task:
            self._pump_task.cancel()
            try:
                await self._pump_task
            except asyncio.CancelledError:
                pass
            self._pump_task = None
        async with self._lock:
            for websocket in list(self.connections):
                with suppress(Exception):
                    await websocket.close()
            self.connections.clear()

    async def register(self, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self.connections.add(websocket)
        await websocket.send_json(self._build_event("snapshot", self.snapshot_provider()))

    async def unregister(self, websocket: WebSocket) -> None:
        async with self._lock:
            self.connections.discard(websocket)

    async def mark_dirty(self) -> None:
        if self.enabled:
            self._dirty.set()

    async def _pump(self) -> None:
        while True:
            await self._dirty.wait()
            await asyncio.sleep(0.1)
            self._dirty.clear()
            payload = self._build_event("snapshot", self.snapshot_provider())
            async with self._lock:
                stale_connections: list[WebSocket] = []
                for websocket in self.connections:
                    try:
                        await websocket.send_json(payload)
                    except Exception:
                        stale_connections.append(websocket)
                for websocket in stale_connections:
                    self.connections.discard(websocket)

    @staticmethod
    def _build_event(event: str, data: dict[str, Any], device_id: str | None = None) -> dict[str, Any]:
        return {
            "event": event,
            "device_id": device_id,
            "timestamp": utc_now_iso(),
            "data": data,
        }

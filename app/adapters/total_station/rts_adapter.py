from __future__ import annotations

import asyncio
from contextlib import suppress
from typing import Any

from app.adapters.total_station.base import BaseTotalStationAdapter
from app.adapters.total_station.rts_protocol import (
    COMMON_RTS_COMMAND_MAP,
    ensure_rts_line_ending,
    parse_rts_response,
    build_ps_window_command,
    build_ps_execute_command,
)
from app.utils.time import normalize_timestamp


class RTSAdapter(BaseTotalStationAdapter):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._reader: asyncio.StreamReader | None = None
        self._server: asyncio.AbstractServer | None = None
        self._client_task: asyncio.Task[None] | None = None
        self._status_signature: tuple[Any, ...] | None = None
        self._buffer = b""
        self._client_connected = asyncio.Event()

    async def stop(self) -> None:
        await super().stop()
        self._client_connected.clear()
        if self._client_task:
            self._client_task.cancel()
            with suppress(asyncio.CancelledError):
                await self._client_task
            self._client_task = None
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None

    async def run(self) -> None:
        if self.device.mode == "tcp_server":
            await self._run_tcp_server()
            return
        await self._run_tcp_client()

    async def query(self, command: str, timeout: float | None = None) -> dict[str, Any]:
        try:
            return await super().query(command, timeout=timeout)
        except asyncio.TimeoutError as exc:
            await self.log("WARNING", f"command timeout / no RTS response: {command.strip()} ({exc})")
            result = {
                "status": "timeout",
                "command": command.strip(),
                "last_command_sent": command.strip(),
                "response_ascii": None,
                "response_hex": None,
                "rc": 20003,
                "rc_text": "timeout error",
            }
            self._response_waiter = None
            return result

    async def future_power_search_start(self) -> dict[str, Any]:
        return await self.query(COMMON_RTS_COMMAND_MAP["start_ps"].command)

    async def future_power_search_stop(self) -> dict[str, Any]:
        return {
            "status": "todo",
            "feature": "power_search_stop",
            "message": "RTS protocol stop PS command is not finalized yet",
        }

    async def future_atr_start(self) -> dict[str, Any]:
        return await self.query(COMMON_RTS_COMMAND_MAP["start_atr"].command)

    async def future_atr_stop(self) -> dict[str, Any]:
        return await self.query(COMMON_RTS_COMMAND_MAP["stop_atr"].command)

    async def future_lock_target(self) -> dict[str, Any]:
        return await self.query(COMMON_RTS_COMMAND_MAP["atr_lock_in"].command)

    async def future_measure_angle_distance(self) -> dict[str, Any]:
        return await self.query(COMMON_RTS_COMMAND_MAP["measure_angle_distance"].command)

    async def set_ps_window(
        self,
        center_hz_rad: float,
        center_v_rad: float,
        range_hz_rad: float,
        range_v_rad: float,
        enabled: int = 1,
    ) -> dict[str, Any]:
        """Set PS Window parameters (command 9043)."""
        command = build_ps_window_command(center_hz_rad, center_v_rad, range_hz_rad, range_v_rad, enabled)
        return await self.send_command(command)

    async def execute_ps(self) -> dict[str, Any]:
        """Execute PS (command 9052)."""
        command = build_ps_execute_command()
        return await self.send_command(command)

    async def send_command(self, command: str) -> dict[str, Any]:
        normalized = ensure_rts_line_ending(command, self.device.line_ending)
        return await super().send_command(normalized)

    async def _run_tcp_client(self) -> None:
        while not self.stopped:
            writer: asyncio.StreamWriter | None = None
            try:
                self._buffer = b""
                await self._push_state(False, "connecting to total station", connection_state="connecting")
                await self.log("INFO", f"connecting to total station {self.device.ip}:{self.device.port}")
                reader, writer = await asyncio.wait_for(
                    asyncio.open_connection(self.device.ip, self.device.port),
                    timeout=self.device.timeout,
                )
                self._reader = reader
                self._writer = writer
                self._client_connected.set()
                await self._push_state(True, "tcp connection established", connection_state="connected")
                await self.log("INFO", f"tcp connection established: {self.device.ip}:{self.device.port}")
                await self._read_loop(reader)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self._client_connected.clear()
                await self._push_state(False, "tcp connection lost", str(exc), connection_state="disconnected", force=True)
                await self.log("ERROR", f"tcp connection lost: {exc}")
                await self.log("INFO", f"retrying in {self.device.reconnect_interval} seconds")
                await self.sleep_or_stop(self.device.reconnect_interval)
            finally:
                self._reader = None
                self._client_connected.clear()
                if writer:
                    try:
                        writer.close()
                        await writer.wait_closed()
                    except Exception:
                        pass
                self._writer = None
                if self.stopped:
                    await self._push_state(False, "total station disconnected", connection_state="disconnected", force=True)

    async def _run_tcp_server(self) -> None:
        while not self.stopped:
            try:
                self._buffer = b""
                self._client_connected.clear()
                self._server = await asyncio.start_server(
                    self._handle_tcp_server_client,
                    host=self.device.ip,
                    port=self.device.port,
                )
                await self._push_state(False, "RTS server started", connection_state="listening", force=True)
                await self.log("INFO", f"RTS server started on {self.device.ip}:{self.device.port}")
                await self._stop_event.wait()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                await self._push_state(False, "RTS server failed", str(exc), connection_state="disconnected", force=True)
                await self.log("ERROR", f"RTS server failed: {exc}")
                await self.log("INFO", f"retrying in {self.device.reconnect_interval} seconds")
                await self.sleep_or_stop(self.device.reconnect_interval)
            finally:
                self._client_connected.clear()
                if self._server is not None:
                    self._server.close()
                    await self._server.wait_closed()
                    self._server = None
                if self._writer and not self._writer.is_closing():
                    self._writer.close()
                    with suppress(Exception):
                        await self._writer.wait_closed()
                self._reader = None
                self._writer = None
                if self.stopped:
                    await self._push_state(False, "total station disconnected", connection_state="disconnected", force=True)

    async def _handle_tcp_server_client(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> None:
        peer = writer.get_extra_info("peername")
        peer_label = self._peer_label(peer)
        if self._client_task and not self._client_task.done():
            await self.log("WARNING", f"extra client rejected from {peer_label}")
            writer.close()
            with suppress(Exception):
                await writer.wait_closed()
            return

        self._reader = reader
        self._writer = writer
        self._client_connected.set()
        await self._push_state(True, f"client connected from {peer_label}", connection_state="connected", force=True)
        await self.log("INFO", f"client connected from {peer_label}")
        self._client_task = asyncio.current_task()
        try:
            for command in self.device.startup_commands:
                await self.send_command(command)
            await self._read_loop(reader)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            await self.log("ERROR", f"client session error: {exc}")
        finally:
            self._client_connected.clear()
            await self.log("INFO", f"client disconnected: {peer_label}")
            writer.close()
            with suppress(Exception):
                await writer.wait_closed()
            self._reader = None
            self._writer = None
            self._client_task = None
            if not self.stopped and self._server is not None:
                await self._push_state(False, "waiting for total station client", connection_state="listening", force=True)

    async def _read_loop(self, reader: asyncio.StreamReader) -> None:
        while not self.stopped:
            try:
                raw = await asyncio.wait_for(reader.read(self.device.buffer_size), timeout=self.device.timeout)
            except asyncio.TimeoutError:
                continue
            if not raw:
                raise ConnectionError("tcp connection closed by peer")
            await self._consume_bytes(raw)

    async def _consume_bytes(self, data: bytes) -> None:
        self._buffer += data
        separator = self.line_ending_bytes()
        while separator in self._buffer:
            frame, self._buffer = self._buffer.split(separator, 1)
            if not frame:
                continue
            await self._handle_frame(frame + separator)

        if len(self._buffer) >= self.device.buffer_size:
            frame = self._buffer
            self._buffer = b""
            await self._handle_frame(frame)

    async def _handle_frame(self, raw: bytes) -> None:
        decoded = parse_rts_response(raw, encoding=self.device.receive_encoding)
        ascii_text = decoded["ascii"]
        hex_text = decoded["hex"]
        rc_code = decoded["rc"]
        rc_text = decoded["rc_text"]
        raw_message = ascii_text or hex_text
        preview_ascii = self._preview(ascii_text)
        preview_hex = self._preview(hex_text)
        await self.log("INFO", f"response received: ascii={preview_ascii} hex={preview_hex}")

        parsed_data = {
            "device_id": self.device.id,
            "source": self.source,
            "timestamp": normalize_timestamp(None),
            "response_ascii": ascii_text,
            "response_hex": hex_text,
            "last_command_sent": self._last_command_sent,
            "rc": rc_code,
            "rc_text": rc_text,
            "success": decoded["success"],
        }

        if rc_code is None:
            parsed_data["parse_error"] = "Unable to parse RC from RTS response"
            await self.log("WARNING", f"parse failed: ascii={preview_ascii} hex={preview_hex}")
            await self.emit_observation(raw_message, parsed_data, status="invalid", timestamp=parsed_data["timestamp"])
        else:
            await self.log("INFO", f"rc parsed: {rc_code} ({rc_text})")
            await self.emit_observation(raw_message, parsed_data, timestamp=parsed_data["timestamp"])

        self.resolve_pending_query(
            {
                "status": "ok" if rc_code == 0 else "error" if rc_code is not None else "parse_error",
                "command": self._last_command_sent,
                "last_command_sent": self._last_command_sent,
                "response_ascii": ascii_text,
                "response_hex": hex_text,
                "rc": rc_code,
                "rc_text": rc_text,
            }
        )

    async def _push_state(
        self,
        online: bool,
        message: str | None,
        last_error: str | None = None,
        connection_state: str | None = None,
        force: bool = False,
    ) -> None:
        signature = (online, message, last_error, connection_state)
        if not force and signature == self._status_signature:
            return
        self._status_signature = signature
        await self.emit_status(
            online=online,
            message=message,
            last_error=last_error,
            connection_state=connection_state,
        )

    @staticmethod
    def _preview(value: str | None, limit: int = 180) -> str:
        if not value:
            return "-"
        clean = value.replace("\r", "\\r").replace("\n", "\\n")
        return clean if len(clean) <= limit else f"{clean[:limit]}..."

    @staticmethod
    def _peer_label(peer: Any) -> str:
        if isinstance(peer, tuple) and len(peer) >= 2:
            return f"{peer[0]}:{peer[1]}"
        return str(peer or "unknown")

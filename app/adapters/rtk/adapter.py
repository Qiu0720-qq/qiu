from __future__ import annotations

import asyncio
from datetime import date
from typing import Any

from app.adapters.base import BaseDeviceAdapter
from app.adapters.rtk.parser import NMEAParseError, parse_nmea_sentence


class _QueueDatagramProtocol(asyncio.DatagramProtocol):
    def __init__(self, queue: asyncio.Queue[Any]) -> None:
        self.queue = queue
        self.transport: asyncio.DatagramTransport | None = None

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        self.transport = transport  # type: ignore[assignment]

    def datagram_received(self, data: bytes, addr: Any) -> None:
        self.queue.put_nowait(("data", data, addr))

    def error_received(self, exc: Exception) -> None:
        self.queue.put_nowait(("error", exc, None))

    def connection_lost(self, exc: Exception | None) -> None:
        self.queue.put_nowait(("closed", exc, None))


class RTKAdapter(BaseDeviceAdapter):
    source = "rtk"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._latest_fields: dict[str, Any] = {}
        self._date_context: date | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._udp_transport: asyncio.DatagramTransport | None = None
        self._tcp_server: asyncio.AbstractServer | None = None
        self._client_tasks: set[asyncio.Task[Any]] = set()

    async def stop(self) -> None:
        await super().stop()
        if self._writer:
            self._writer.close()
        if self._udp_transport:
            self._udp_transport.close()
        if self._tcp_server:
            self._tcp_server.close()
            await self._tcp_server.wait_closed()
            self._tcp_server = None
        for task in list(self._client_tasks):
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    async def run(self) -> None:
        if self.device.protocol == "tcp_client":
            await self._run_tcp_client()
            return
        if self.device.protocol == "tcp_server":
            await self._run_tcp_server()
            return
        if self.device.protocol == "udp_listener":
            await self._run_udp_listener()
            return
        raise ValueError(f"Unsupported RTK protocol: {self.device.protocol}")

    async def _run_tcp_client(self) -> None:
        while not self.stopped:
            writer: asyncio.StreamWriter | None = None
            try:
                await self.log("INFO", f"Connecting to RTK TCP source {self.device.ip}:{self.device.port}")
                reader, writer = await asyncio.wait_for(
                    asyncio.open_connection(self.device.ip, self.device.port),
                    timeout=self.device.timeout,
                )
                self._writer = writer
                await self.emit_status(True, "Connected to RTK device")
                while not self.stopped:
                    line = await asyncio.wait_for(reader.readline(), timeout=self.device.timeout)
                    if not line:
                        raise ConnectionError("RTK TCP connection closed by peer")
                    await self._process_payload(line.decode("utf-8", errors="ignore"))
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                await self.emit_status(False, "RTK connection lost", str(exc))
                await self.log("ERROR", f"RTK TCP client error: {exc}")
                await self.sleep_or_stop(self.device.reconnect_interval)
            finally:
                if writer:
                    try:
                        writer.close()
                        await writer.wait_closed()
                    except Exception:
                        pass
                self._writer = None

    async def _run_udp_listener(self) -> None:
        while not self.stopped:
            queue: asyncio.Queue[Any] = asyncio.Queue()
            transport: asyncio.DatagramTransport | None = None
            try:
                await self.log("INFO", f"Binding RTK UDP listener on {self.device.ip}:{self.device.port}")
                loop = asyncio.get_running_loop()
                transport, _ = await loop.create_datagram_endpoint(
                    lambda: _QueueDatagramProtocol(queue),
                    local_addr=(self.device.ip, self.device.port),
                )
                self._udp_transport = transport
                await self.emit_status(True, "RTK UDP listener active")
                while not self.stopped:
                    try:
                        event_type, payload, _ = await asyncio.wait_for(
                            queue.get(),
                            timeout=self.device.timeout,
                        )
                    except asyncio.TimeoutError:
                        continue
                    if event_type == "data":
                        await self._process_payload(payload.decode("utf-8", errors="ignore"))
                    elif event_type == "error":
                        raise ConnectionError(str(payload))
                    else:
                        raise ConnectionError("RTK UDP listener closed")
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                await self.emit_status(False, "RTK UDP listener stopped", str(exc))
                await self.log("ERROR", f"RTK UDP listener error: {exc}")
                await self.sleep_or_stop(self.device.reconnect_interval)
            finally:
                if transport:
                    transport.close()
                self._udp_transport = None

    async def _run_tcp_server(self) -> None:
        while not self.stopped:
            try:
                self._tcp_server = await asyncio.start_server(
                    self._handle_tcp_server_client,
                    host=self.device.ip,
                    port=self.device.port,
                )
                await self.log("INFO", f"RTK TCP server started on {self.device.ip}:{self.device.port}")
                await self.log("INFO", "RTK TCP server listening, waiting for client")
                async with self._tcp_server:
                    await self._tcp_server.serve_forever()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                await self.emit_status(False, "RTK TCP server stopped", str(exc))
                await self.log("ERROR", f"RTK TCP server error: {exc}")
                await self.sleep_or_stop(self.device.reconnect_interval)
            finally:
                if self._tcp_server:
                    self._tcp_server.close()
                    try:
                        await self._tcp_server.wait_closed()
                    except Exception:
                        pass
                    self._tcp_server = None

    async def _handle_tcp_server_client(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> None:
        peer = writer.get_extra_info("peername")
        task = asyncio.current_task()
        if task:
            self._client_tasks.add(task)
        try:
            await self.log("INFO", f"RTK TCP client connected: {peer}")
            await self.emit_status(True, f"RTK TCP client connected: {peer}")
            while not self.stopped:
                line = await asyncio.wait_for(reader.readline(), timeout=self.device.timeout)
                if not line:
                    raise ConnectionError("RTK TCP client closed the connection")
                text = line.decode("utf-8", errors="ignore")
                await self.log("INFO", f"NMEA received: {text.strip()}")
                await self._process_payload(text)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            await self.log("WARNING", f"RTK TCP client disconnected: {peer}; reason={exc}")
            if not self.stopped:
                await self.handle_waiting_for_client_state()
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass
            if task:
                self._client_tasks.discard(task)

    async def _process_payload(self, payload: str) -> None:
        for raw_line in payload.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            try:
                parsed = parse_nmea_sentence(line, date_context=self._date_context)
                if "date_context" in parsed:
                    self._date_context = parsed["date_context"]
                parsed.pop("date_context", None)
                timestamp = parsed.pop("timestamp", None)
                self._latest_fields.update(parsed)
                snapshot = {
                    "device_id": self.device.id,
                    "source": self.source,
                    **self._latest_fields,
                    "timestamp": timestamp,
                }
                await self.emit_observation(line, snapshot, timestamp=timestamp)
            except NMEAParseError as exc:
                await self.log("WARNING", f"RTK NMEA parse failed: {exc}; raw={line}")
                await self.emit_observation(
                    line,
                    {"device_id": self.device.id, "source": self.source, "error": str(exc)},
                    status="invalid",
                )

    async def handle_waiting_for_client_state(self) -> None:
        await self.emit_status(False, "RTK TCP server listening, waiting for client")

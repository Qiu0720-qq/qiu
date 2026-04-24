from __future__ import annotations

import asyncio
from datetime import date
from typing import Any

import serial

from app.adapters.base import BaseDeviceAdapter
from app.adapters.rtk.parser import NMEAParseError, parse_nmea_sentence
from app.utils.polycrc32 import polycrc32_hex


class BluetoothSerialRTKAdapter(BaseDeviceAdapter):
    source = "rtk"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._serial: serial.Serial | None = None
        self._latest_fields: dict[str, Any] = {}
        self._date_context: date | None = None
        self._auth_task: asyncio.Task[Any] | None = None
        self._write_lock = asyncio.Lock()
        self._status_signature: tuple[Any, ...] | None = None
        self._data_link_status = "disconnected"
        self._auth_status = "not_started"
        self._auth_message: str | None = None
        self._version_received = False
        self._devinfo_received = False

    async def stop(self) -> None:
        await super().stop()
        if self._auth_task:
            self._auth_task.cancel()
            try:
                await self._auth_task
            except asyncio.CancelledError:
                pass
            self._auth_task = None
        if self._serial and self._serial.is_open:
            self._serial.close()

    async def run(self) -> None:
        if not self.device.com_port:
            raise ValueError("Bluetooth serial RTK requires com_port")
        while not self.stopped:
            serial_port: serial.Serial | None = None
            try:
                self._reset_session_state()
                await self._push_state(
                    online=False,
                    message=f"Opening COM port {self.device.com_port}",
                    data_link_status="opening_port",
                    auth_status="not_started",
                    auth_message=None,
                )
                await self.log("INFO", f"opening COM port {self.device.com_port} @ {self.device.baudrate}")
                serial_port = await asyncio.to_thread(self._open_serial)
                self._serial = serial_port
                await self.log("INFO", f"serial port opened: {self.device.com_port} @ {self.device.baudrate}")
                await self._push_state(
                    online=True,
                    message=f"serial port opened: {self.device.com_port}",
                    data_link_status="port_open",
                    auth_status="pending" if self.device.auth_required else "ok",
                    auth_message="Auth pending" if self.device.auth_required else "Auth not required",
                )
                self._auth_task = asyncio.create_task(self._auth_worker(), name=f"{self.device.id}-auth")

                while not self.stopped:
                    raw = await asyncio.wait_for(asyncio.to_thread(self._readline), timeout=self.device.timeout + 1.0)
                    if raw is None:
                        continue
                    line = raw.strip()
                    if not line:
                        continue
                    await self._process_line(line)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                await self._push_state(
                    online=False,
                    message="RTK Bluetooth serial connection lost",
                    last_error=str(exc),
                    data_link_status="error",
                    auth_status=self._auth_status,
                    auth_message=self._auth_message,
                    force=True,
                )
                await self.log("ERROR", f"RTK Bluetooth serial error: {exc}")
                await self.sleep_or_stop(self.device.reconnect_interval)
            finally:
                if self._auth_task:
                    self._auth_task.cancel()
                    try:
                        await self._auth_task
                    except asyncio.CancelledError:
                        pass
                    self._auth_task = None
                if serial_port and serial_port.is_open:
                    serial_port.close()
                self._serial = None

    def _reset_session_state(self) -> None:
        self._latest_fields = {}
        self._date_context = None
        self._status_signature = None
        self._data_link_status = "disconnected"
        self._auth_status = "not_started"
        self._auth_message = None
        self._version_received = False
        self._devinfo_received = False

    def _open_serial(self) -> serial.Serial:
        return serial.Serial(
            port=self.device.com_port,
            baudrate=self.device.baudrate,
            timeout=1.0,
            write_timeout=2.0,
            bytesize=serial.EIGHTBITS,
            parity=serial.PARITY_NONE,
            stopbits=serial.STOPBITS_ONE,
        )

    def _readline(self) -> str | None:
        if self._serial is None:
            return None
        payload = self._serial.readline()
        if not payload:
            return None
        return payload.decode("utf-8", errors="ignore")

    async def _write_line(self, command: str) -> None:
        if self._serial is None:
            raise RuntimeError("Serial port is not open")
        async with self._write_lock:
            await asyncio.to_thread(self._serial.write, f"{command}\r\n".encode("ascii"))
            await asyncio.to_thread(self._serial.flush)

    async def _auth_worker(self) -> None:
        if not self.device.auth_required:
            await self._try_send_devinfo()
            return

        while not self.stopped and self._serial and self._serial.is_open:
            if not self._version_received and self._auth_status != "ok":
                result = await self._try_send_version()
                if not result:
                    await self.log("INFO", "devinfo skipped or retrying")
                    await self.sleep_or_stop(self.device.reconnect_interval)
                    continue
            if not self._devinfo_received:
                result = await self._try_send_devinfo()
                if not result:
                    await self.log("INFO", "devinfo skipped or retrying")
                    await self.sleep_or_stop(self.device.reconnect_interval)
                    continue
            await self.sleep_or_stop(self.device.reconnect_interval)

    async def _try_send_version(self) -> bool:
        if not self.device.bt_mac:
            self._auth_status = "failed"
            self._auth_message = "Missing bt_mac"
            await self._push_state(
                online=True,
                message="Bluetooth auth configuration invalid",
                data_link_status=self._data_link_status,
                auth_status=self._auth_status,
                auth_message=self._auth_message,
                force=True,
            )
            return False

        auth_token = polycrc32_hex(self.device.bt_mac)
        try:
            await self._push_state(
                online=True,
                message="RTK auth background attempt running",
                data_link_status=self._data_link_status if self._data_link_status != "disconnected" else "port_open",
                auth_status="pending",
                auth_message="Auth pending",
            )
            await self._write_line(f"VERSION {auth_token}")
            await self.log("INFO", f"auth command sent: VERSION {auth_token}")
            return True
        except serial.SerialTimeoutException as exc:
            self._auth_status = "timeout"
            self._auth_message = "VERSION write timeout"
            await self.log("WARNING", f"auth response timeout: {exc}")
            await self._push_state(
                online=True,
                message="RTK auth command timeout",
                data_link_status=self._data_link_status if self._data_link_status != "disconnected" else "port_open",
                auth_status=self._auth_status,
                auth_message=self._auth_message,
                force=True,
            )
            return False
        except Exception as exc:
            self._auth_status = "failed"
            self._auth_message = f"VERSION failed: {exc}"
            await self.log("ERROR", f"auth response failed: {exc}")
            await self._push_state(
                online=True,
                message="RTK auth command failed",
                data_link_status=self._data_link_status if self._data_link_status != "disconnected" else "port_open",
                auth_status=self._auth_status,
                auth_message=self._auth_message,
                force=True,
            )
            return False

    async def _try_send_devinfo(self) -> bool:
        try:
            await self._write_line("devinfo")
            await self.log("INFO", "devinfo sent")
            return True
        except serial.SerialTimeoutException as exc:
            await self.log("WARNING", f"devinfo skipped or retrying: {exc}")
            return False
        except Exception as exc:
            await self.log("WARNING", f"devinfo skipped or retrying: {exc}")
            return False

    async def _process_line(self, line: str) -> None:
        if line.startswith("#version"):
            await self._handle_version_line(line)
            return
        if line.startswith("#devinfo"):
            await self._handle_devinfo_line(line)
            return
        if line.startswith("$"):
            await self._handle_nmea_line(line)
            return
        await self.log("INFO", f"RTK raw ASCII received: {line}")
        snapshot = self._build_snapshot(
            {
                "ascii_message": line,
                "message_type": "raw_ascii",
            }
        )
        await self.emit_observation(line, snapshot, status="raw")
        await self._push_state(
            online=True,
            message="Receiving RTK serial messages",
            data_link_status=self._data_link_status,
            auth_status=self._auth_status,
            auth_message=self._auth_message,
        )

    async def _handle_version_line(self, line: str) -> None:
        version_info = self._parse_hash_line(line)
        message_upper = line.upper()
        if "NG" in message_upper or "FAIL" in message_upper:
            self._auth_status = "failed"
            self._auth_message = "VERSION auth NG"
            await self.log("ERROR", f"auth response failed: {line}")
            await self._push_state(
                online=True,
                message="VERSION auth NG",
                data_link_status=self._data_link_status if self._data_link_status != "disconnected" else "port_open",
                auth_status=self._auth_status,
                auth_message=self._auth_message,
                force=True,
            )
            return
        self._version_received = True
        self._auth_status = "ok"
        self._auth_message = "VERSION auth OK"
        self._latest_fields.update({"version_info": version_info, "message_type": "version"})
        await self.log("INFO", f"auth response ok: {line}")
        await self.emit_observation(line, self._build_snapshot(), status="ok")
        await self._push_state(
            online=True,
            message="VERSION auth OK",
            data_link_status=self._data_link_status if self._data_link_status != "disconnected" else "port_open",
            auth_status=self._auth_status,
            auth_message=self._auth_message,
            force=True,
        )

    async def _handle_devinfo_line(self, line: str) -> None:
        self._devinfo_received = True
        devinfo = self._parse_hash_line(line)
        self._latest_fields.update({"device_info": devinfo, "message_type": "devinfo"})
        await self.emit_observation(line, self._build_snapshot(), status="ok")
        await self._push_state(
            online=True,
            message="Receiving RTK serial messages",
            data_link_status=self._data_link_status if self._data_link_status != "disconnected" else "port_open",
            auth_status=self._auth_status,
            auth_message=self._auth_message,
        )

    async def _handle_nmea_line(self, line: str) -> None:
        await self.log("INFO", f"nmea received: {line}")
        try:
            parsed = parse_nmea_sentence(line, date_context=self._date_context)
            if "date_context" in parsed:
                self._date_context = parsed["date_context"]
            parsed.pop("date_context", None)
            timestamp = parsed.pop("timestamp", None)
            self._latest_fields.update(parsed)
            self._data_link_status = "receiving"
            if self._auth_status != "ok":
                suffix = f" ({self._auth_status})" if self._auth_status and self._auth_status != "pending" else ""
                self._auth_message = f"RTK data receiving, auth incomplete{suffix}"
            await self.emit_observation(line, self._build_snapshot({"timestamp": timestamp}), timestamp=timestamp)
            await self._push_state(
                online=True,
                message="Receiving RTK serial messages",
                data_link_status="receiving",
                auth_status=self._auth_status,
                auth_message=self._auth_message,
            )
        except NMEAParseError as exc:
            await self.log("WARNING", f"RTK NMEA parse failed: {exc}; raw={line}")
            await self.emit_observation(
                line,
                self._build_snapshot(
                    {
                        "error": str(exc),
                        "message_type": "invalid_nmea",
                    }
                ),
                status="invalid",
            )

    def _build_snapshot(self, extra_fields: dict[str, Any] | None = None) -> dict[str, Any]:
        snapshot = {
            "device_id": self.device.id,
            "source": self.source,
            **self._latest_fields,
            "auth_status": self._auth_status,
            "auth_message": self._auth_message,
            "data_link_status": self._data_link_status,
        }
        if extra_fields:
            snapshot.update({key: value for key, value in extra_fields.items() if value is not None})
        return snapshot

    async def _push_state(
        self,
        online: bool,
        message: str | None,
        data_link_status: str,
        auth_status: str | None,
        auth_message: str | None,
        last_error: str | None = None,
        force: bool = False,
    ) -> None:
        self._data_link_status = data_link_status
        if auth_status is not None:
            self._auth_status = auth_status
        self._auth_message = auth_message
        signature = (online, message, last_error, data_link_status, self._auth_status, self._auth_message)
        if not force and signature == self._status_signature:
            return
        self._status_signature = signature
        await self.emit_status(
            online=online,
            message=message,
            last_error=last_error,
            connection_state=data_link_status,
            auth_status=self._auth_status,
            auth_message=self._auth_message,
        )

    @staticmethod
    def _parse_hash_line(line: str) -> dict[str, Any]:
        parts = [part.strip() for part in line.split(",")]
        if not parts:
            return {"raw": line}
        label = parts[0].lstrip("#")
        values = [value for value in parts[1:] if value]
        return {
            "label": label,
            "values": values,
            "raw": line,
        }

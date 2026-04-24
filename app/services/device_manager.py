from __future__ import annotations

import asyncio
from typing import Any, Awaitable, Callable

from app.adapters.base import BaseDeviceAdapter
from app.adapters.rtk.adapter import RTKAdapter
from app.adapters.rtk.bluetooth_serial_adapter import BluetoothSerialRTKAdapter
from app.adapters.total_station.generic_ascii_adapter import GenericASCIIAdapter
from app.adapters.total_station.rts_adapter import RTSAdapter
from app.adapters.total_station.rts_protocol import (
    build_atr_search_command,
    build_change_face_command,
    build_lock_in_command,
    build_power_search_command,
    build_ps_search_window_command,
    build_ps_set_range_command,
    build_ps_window_command,
    build_ps_execute_command,
    command_catalog,
    ensure_rts_line_ending,
)
from app.config import AppConfig, DeviceConfig
from app.database import Database
from app.models import DeviceRuntimeState
from app.schemas import PositionSolution, UnifiedObservation
from app.services.log_service import LogService
from app.services.storage import StorageService
from app.utils.time import utc_now_iso


class DeviceManager:
    def __init__(
        self,
        settings: AppConfig,
        database: Database,
        log_service: LogService,
        storage_service: StorageService,
        dirty_callback: Callable[[], Awaitable[None]],
    ) -> None:
        self.settings = settings
        self.database = database
        self.log_service = log_service
        self.storage_service = storage_service
        self._dirty_callback = dirty_callback
        self.runtimes: dict[str, DeviceRuntimeState] = {}
        self._build_runtimes()

    def _build_runtimes(self) -> None:
        self.runtimes = {}
        for device in self.settings.devices:
            self.runtimes[device.id] = DeviceRuntimeState(config=device)
            self.database.upsert_device(device)

    async def start_enabled_devices(self) -> None:
        for device in self.settings.devices:
            if device.enabled and device.auto_connect:
                await self.connect_device(device.id)

    async def shutdown(self) -> None:
        for device_id in list(self.runtimes):
            await self.disconnect_device(device_id)

    async def reload_settings(self, settings: AppConfig) -> None:
        self.settings = settings
        self.storage_service.update_settings(settings)
        await self.shutdown()
        self._build_runtimes()
        await self.start_enabled_devices()

    async def connect_device(self, device_id: str) -> bool:
        runtime = self.runtimes.get(device_id)
        if runtime is None:
            return False
        if runtime.task and not runtime.task.done():
            return True

        if runtime.config.type == "rtk":
            runtime.connection_state = "opening_port"
            runtime.data_link_status = "opening_port"
            runtime.transport_status = None
            runtime.protocol_status = None
            runtime.auth_status = "not_started"
        else:
            initial_transport = "listening" if runtime.config.mode == "tcp_server" else "connecting"
            runtime.connection_state = initial_transport
            runtime.data_link_status = initial_transport
            runtime.transport_status = initial_transport
            runtime.protocol_status = "idle"
            self._reset_total_station_action_statuses(runtime)

        runtime.auth_message = None
        runtime.last_error = None
        adapter = self._create_adapter(runtime.config)
        runtime.adapter = adapter
        runtime.task = asyncio.create_task(self._run_adapter(runtime, adapter), name=f"device-{device_id}")
        await self._dirty_callback()
        return True

    async def disconnect_device(self, device_id: str) -> bool:
        runtime = self.runtimes.get(device_id)
        if runtime is None:
            return False
        if runtime.adapter:
            await runtime.adapter.stop()
        current_task = runtime.task
        if current_task:
            try:
                await asyncio.wait_for(current_task, timeout=2.0)
            except asyncio.TimeoutError:
                if not current_task.done():
                    current_task.cancel()
                try:
                    await current_task
                except asyncio.CancelledError:
                    pass
            except asyncio.CancelledError:
                pass
        runtime.task = None
        runtime.adapter = None
        runtime.online = False
        runtime.connection_state = "disconnected"
        runtime.data_link_status = "disconnected"
        runtime.transport_status = "disconnected" if runtime.config.type == "total_station" else None
        runtime.protocol_status = "idle" if runtime.config.type == "total_station" else None
        if runtime.config.type == "total_station":
            self._reset_total_station_action_statuses(runtime)
        runtime.auth_status = "not_started"
        runtime.auth_message = None
        runtime.last_error = None
        self.database.update_device_runtime_status(device_id, online=False, last_error=None)
        await self._dirty_callback()
        return True

    async def send_device_command(
        self,
        device_id: str,
        command: str,
        timeout: float | None = None,
        await_response: bool = True,
    ) -> dict[str, Any]:
        runtime = self._require_total_station(device_id)
        if runtime.transport_status != "connected":
            raise ValueError(f"Total station client is not connected: {device_id}")

        runtime.last_command_sent = command.strip()
        runtime.transport_status = "connected"
        runtime.data_link_status = "connected"
        runtime.connection_state = "connected"
        runtime.protocol_status = "waiting_response" if await_response else "idle"
        runtime.last_error = None
        await self._dirty_callback()

        result = (
            await runtime.adapter.query(command, timeout=timeout)
            if await_response
            else await runtime.adapter.send_command(command)
        )

        runtime.transport_status = "connected"
        runtime.data_link_status = "connected"
        runtime.connection_state = "connected"
        if result.get("status") == "timeout":
            runtime.protocol_status = "timeout"
            runtime.last_error = "command timeout / no RTS response"
        elif result.get("status") == "parse_error":
            runtime.protocol_status = "parse_error"
            runtime.last_error = "RTS response parse failed"
        else:
            runtime.protocol_status = "ok" if await_response else "idle"
        await self._dirty_callback()
        return result

    async def send_device_raw_bytes(self, device_id: str, hex_data: str) -> dict[str, Any]:
        runtime = self._require_total_station(device_id)
        if runtime.transport_status != "connected":
            raise ValueError(f"Total station client is not connected: {device_id}")
        payload = bytes.fromhex(hex_data)
        runtime.last_command_sent = payload.hex(" ").upper()
        result = await runtime.adapter.send_raw_bytes(payload)
        await self._dirty_callback()
        return result

    async def total_station_future_action(self, device_id: str, action: str) -> dict[str, Any]:
        runtime = self._require_total_station(device_id)
        if runtime.transport_status != "connected":
            raise ValueError(f"Total station client is not connected: {device_id}")
        if action == "power_search_start":
            return await runtime.adapter.future_power_search_start()
        if action == "power_search_stop":
            return await runtime.adapter.future_power_search_stop()
        if action == "atr_start":
            return await runtime.adapter.future_atr_start()
        if action == "atr_stop":
            return await runtime.adapter.future_atr_stop()
        if action == "lock_target":
            return await runtime.adapter.future_lock_target()
        if action == "measure_angle_distance":
            return await runtime.adapter.future_measure_angle_distance()
        raise ValueError(f"Unsupported future action: {action}")

    def list_total_station_commands(self, device_id: str) -> list[dict[str, str]]:
        runtime = self.runtimes.get(device_id)
        if runtime is None or runtime.config.type != "total_station":
            raise ValueError(f"Device not available: {device_id}")
        return command_catalog()

    async def total_station_change_face(self, device_id: str, timeout: float | None = None) -> dict[str, Any]:
        runtime = self._require_connected_total_station(device_id)
        result = await self._execute_named_total_station_command(
            runtime,
            "AUT_ChangeFace",
            build_change_face_command(),
            timeout=timeout,
        )
        result["ui_status"] = "face changed" if self._result_success(result) else "change face failed"
        return result

    async def total_station_atr_search(
        self,
        device_id: str,
        horizontal_angle: str,
        vertical_angle: str,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        runtime = self._require_connected_total_station(device_id)
        result = await self._execute_named_total_station_command(
            runtime,
            "AUT_Search",
            build_atr_search_command(horizontal_angle, vertical_angle),
            timeout=timeout,
        )
        runtime.atr_status = "atr search started" if self._result_success(result) else "atr search failed"
        await self._dirty_callback()
        result["ui_status"] = runtime.atr_status
        return result

    async def total_station_lock_in_track(self, device_id: str, timeout: float | None = None) -> dict[str, Any]:
        runtime = self._require_connected_total_station(device_id)
        result = await self._execute_named_total_station_command(
            runtime,
            "AUT_LockIn",
            build_lock_in_command(),
            timeout=timeout,
        )
        runtime.tracking_status = "tracking" if self._result_success(result) else "tracking failed"
        await self._dirty_callback()
        result["ui_status"] = runtime.tracking_status
        return result

    async def total_station_power_search(self, device_id: str, timeout: float | None = None) -> dict[str, Any]:
        runtime = self._require_connected_total_station(device_id)
        result = await self._execute_named_total_station_command(
            runtime,
            "AUT_PS_SearchNext",
            build_power_search_command(),
            timeout=timeout,
        )
        runtime.power_search_status = "power search running" if self._result_success(result) else "power search failed"
        await self._dirty_callback()
        result["ui_status"] = runtime.power_search_status
        return result

    async def total_station_set_ps_window(
        self,
        device_id: str,
        horizontal_angle: str,
        vertical_angle: str,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        runtime = self._require_connected_total_station(device_id)
        search_window_command = build_ps_search_window_command(horizontal_angle, vertical_angle)
        range_command = build_ps_set_range_command(horizontal_angle, vertical_angle)

        first_result = await self._execute_named_total_station_command(
            runtime,
            "AUT_PS_SearchWindow",
            search_window_command,
            timeout=timeout,
        )
        if not self._result_success(first_result):
            runtime.ps_window_status = "ps window config failed"
            await self._dirty_callback()
            first_result["ui_status"] = runtime.ps_window_status
            return first_result

        second_result = await self._execute_named_total_station_command(
            runtime,
            "AUT_PS_SetRange",
            range_command,
            timeout=timeout,
        )
        runtime.ps_window_status = "ps window configured" if self._result_success(second_result) else "ps window config failed"
        await self._dirty_callback()
        second_result["ui_status"] = runtime.ps_window_status
        second_result["sequence"] = [
            {
                "command_name": "AUT_PS_SearchWindow",
                "command": search_window_command,
                "status": first_result.get("status"),
                "rc": first_result.get("rc"),
                "rc_text": first_result.get("rc_text"),
            },
            {
                "command_name": "AUT_PS_SetRange",
                "command": range_command,
                "status": second_result.get("status"),
                "rc": second_result.get("rc"),
                "rc_text": second_result.get("rc_text"),
            },
        ]
        return second_result

    async def total_station_set_ps_window_v2(
        self,
        device_id: str,
        center_hz_deg: float,
        center_v_deg: float,
        range_hz_deg: float,
        range_v_deg: float,
        center_hz_rad: float | None = None,
        center_v_rad: float | None = None,
        range_hz_rad: float | None = None,
        range_v_rad: float | None = None,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        """
        Set PS Window with individual parameters (command 9043).

        Accepts both degree and radian values for logging purposes.
        Actual command uses radian values.

        Parameters:
            device_id: Target device ID
            center_hz_deg: Center horizontal angle in degrees
            center_v_deg: Center vertical angle in degrees
            range_hz_deg: Horizontal range in degrees
            range_v_deg: Vertical range in degrees
            center_hz_rad: Center horizontal angle in radians (used for command)
            center_v_rad: Center vertical angle in radians (used for command)
            range_hz_rad: Horizontal range in radians (used for command)
            range_v_rad: Vertical range in radians (used for command)
            timeout: Command timeout in seconds
        """
        runtime = self._require_connected_total_station(device_id)

        # Use provided radian values or fall back to converting from degrees
        if center_hz_rad is None or center_v_rad is None or range_hz_rad is None or range_v_rad is None:
            import math
            center_hz_rad = center_hz_rad or center_hz_deg * (math.pi / 180)
            center_v_rad = center_v_rad or center_v_deg * (math.pi / 180)
            range_hz_rad = range_hz_rad or range_hz_deg * (math.pi / 180)
            range_v_rad = range_v_rad or range_v_deg * (math.pi / 180)

        command = build_ps_window_command(center_hz_rad, center_v_rad, range_hz_rad, range_v_rad, enabled=1)

        result = await self._execute_named_total_station_command(
            runtime,
            "AUT_PS_SetWindow",
            command,
            timeout=timeout,
        )

        runtime.ps_window_status = "ps window configured" if self._result_success(result) else "ps window config failed"
        await self._dirty_callback()

        # Add detailed logging info
        result["ui_status"] = runtime.ps_window_status
        result["input_degrees"] = {
            "center_hz": center_hz_deg,
            "center_v": center_v_deg,
            "range_hz": range_hz_deg,
            "range_v": range_v_deg,
        }
        result["converted_radians"] = {
            "center_hz": center_hz_rad,
            "center_v": center_v_rad,
            "range_hz": range_hz_rad,
            "range_v": range_v_rad,
        }

        return result

    async def total_station_execute_ps(
        self,
        device_id: str,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        """
        Execute PS (command 9052).

        Parameters:
            device_id: Target device ID
            timeout: Command timeout in seconds
        """
        runtime = self._require_connected_total_station(device_id)
        command = build_ps_execute_command()

        result = await self._execute_named_total_station_command(
            runtime,
            "AUT_PS_Execute",
            command,
            timeout=timeout,
        )

        runtime.power_search_status = "ps execution started" if self._result_success(result) else "ps execution failed"
        await self._dirty_callback()
        result["ui_status"] = runtime.power_search_status

        return result

    def list_devices(self) -> list[dict[str, Any]]:
        snapshots = [self._runtime_to_dict(runtime) for runtime in self.runtimes.values()]
        return sorted(snapshots, key=lambda item: (item["type"], item["id"]))

    def get_device(self, device_id: str) -> dict[str, Any] | None:
        runtime = self.runtimes.get(device_id)
        if runtime is None:
            return None
        return self._runtime_to_dict(runtime)

    def list_observations(
        self,
        device_id: str | None = None,
        source: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        return self.database.list_observations(device_id=device_id, source=source, limit=limit)

    def latest_observations(self) -> dict[str, Any]:
        by_device = {
            device_id: runtime.latest_observation
            for device_id, runtime in self.runtimes.items()
            if runtime.latest_observation
        }
        return {
            "rtk": self.database.get_latest_observation("rtk"),
            "total_station": self.database.get_latest_observation("total_station"),
            "by_device": by_device,
        }

    def latest_positions(self) -> list[dict[str, Any]]:
        return [
            runtime.latest_position
            for runtime in self.runtimes.values()
            if runtime.latest_position is not None
        ]

    def status_snapshot(self) -> dict[str, Any]:
        return {
            "server_time": utc_now_iso(),
            "device_count": len(self.runtimes),
            "online_device_count": sum(1 for runtime in self.runtimes.values() if runtime.online),
            "observation_count": self.database.count_observations(),
            "devices": self.list_devices(),
            "latest_observations": self.latest_observations(),
            "latest_positions": self.latest_positions(),
            "recent_logs": self.log_service.recent(20),
        }

    async def _run_adapter(self, runtime: DeviceRuntimeState, adapter: BaseDeviceAdapter) -> None:
        try:
            await adapter.run()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            runtime.online = False
            runtime.last_error = str(exc)
            if runtime.config.type == "total_station":
                runtime.transport_status = "disconnected"
            self.database.update_device_runtime_status(runtime.config.id, False, last_error=str(exc))
            self.log_service.record("ERROR", f"Device task crashed: {exc}", runtime.config.id)
            await self._dirty_callback()
        finally:
            runtime.task = None
            runtime.adapter = None

    def _create_adapter(self, device: DeviceConfig) -> BaseDeviceAdapter:
        adapter_kwargs = {
            "device": device,
            "observation_callback": self.handle_observation,
            "status_callback": self.handle_status,
            "log_callback": self.handle_log,
        }
        if device.type == "rtk":
            if device.protocol in {"bluetooth_serial", "serial"}:
                return BluetoothSerialRTKAdapter(**adapter_kwargs)
            return RTKAdapter(**adapter_kwargs)
        if device.type == "total_station" and device.protocol == "rts":
            return RTSAdapter(**adapter_kwargs)
        if device.type == "total_station" and device.protocol == "generic_ascii":
            return GenericASCIIAdapter(**adapter_kwargs)
        raise ValueError(f"Unsupported device configuration: {device.type}/{device.protocol}")

    async def handle_observation(
        self,
        observation: UnifiedObservation,
        position: PositionSolution | None,
    ) -> None:
        runtime = self.runtimes[observation.device_id]
        self.storage_service.save_raw_message(observation.device_id, observation.timestamp, observation.raw_message)
        self.storage_service.save_parsed_observation(observation)
        observation.id = self.database.insert_observation(observation)
        runtime.latest_observation = observation.model_dump()
        runtime.online = True
        runtime.last_seen = observation.timestamp
        runtime.last_error = None
        if observation.source == "total_station":
            runtime.transport_status = "connected"
            runtime.data_link_status = "connected"
            runtime.connection_state = "connected"
            runtime.last_response_ascii = observation.parsed_data.get("response_ascii")
            runtime.last_response_hex = observation.parsed_data.get("response_hex")
            runtime.last_rc = observation.parsed_data.get("rc")
            runtime.last_rc_message = observation.parsed_data.get("rc_text")
            runtime.last_command_sent = observation.parsed_data.get("last_command_sent", runtime.last_command_sent)
            runtime.protocol_status = "parse_error" if observation.status == "invalid" else "ok"
            self._ensure_total_station_action_statuses(runtime)
        if position:
            runtime.latest_position = position.model_dump()
        self.database.update_device_runtime_status(
            observation.device_id,
            online=True,
            last_seen=observation.timestamp,
            last_error=None,
        )
        await self._dirty_callback()

    async def handle_status(
        self,
        device_id: str,
        online: bool,
        message: str | None = None,
        last_error: str | None = None,
        connection_state: str | None = None,
        auth_status: str | None = None,
        auth_message: str | None = None,
    ) -> None:
        runtime = self.runtimes[device_id]
        runtime.online = online
        if last_error is not None:
            runtime.last_error = last_error
        elif online:
            runtime.last_error = None

        if runtime.config.type == "total_station":
            if connection_state == "listening":
                runtime.transport_status = "listening"
            elif connection_state == "connecting":
                runtime.transport_status = "connecting"
            elif connection_state == "connected" or online:
                runtime.transport_status = "connected"
            else:
                runtime.transport_status = "disconnected"

            runtime.data_link_status = runtime.transport_status
            runtime.connection_state = runtime.transport_status
            self._ensure_total_station_action_statuses(runtime)
        else:
            if connection_state:
                runtime.data_link_status = connection_state
                runtime.connection_state = connection_state
            elif last_error:
                runtime.data_link_status = "error"
                runtime.connection_state = "error"
            elif online:
                runtime.data_link_status = "connected"
                runtime.connection_state = "connected"
            elif message and ("waiting for client" in message.lower() or "listening" in message.lower()):
                runtime.data_link_status = "connecting"
                runtime.connection_state = "connecting"
            else:
                runtime.data_link_status = "disconnected"
                runtime.connection_state = "disconnected"

        if auth_status is not None:
            runtime.auth_status = auth_status
        if auth_message is not None:
            runtime.auth_message = auth_message
        if online:
            runtime.last_seen = utc_now_iso()
        self.database.update_device_runtime_status(device_id, online, runtime.last_seen, last_error)
        if message:
            transitional_states = {
                "connecting",
                "opening_port",
                "port_open",
                "receiving",
                "connected",
                "listening",
                "timeout",
                "parse_error",
            }
            level = "ERROR" if last_error else "INFO" if online or connection_state in transitional_states else "WARNING"
            self.log_service.record(level, message, device_id)
        await self._dirty_callback()

    async def handle_log(self, level: str, message: str, device_id: str | None = None) -> None:
        self.log_service.record(level, message, device_id)

    def _require_total_station(self, device_id: str) -> DeviceRuntimeState:
        runtime = self.runtimes.get(device_id)
        if runtime is None or runtime.adapter is None:
            raise ValueError(f"Device not available: {device_id}")
        if runtime.config.type != "total_station":
            raise ValueError(f"Command channel not supported for device: {device_id}")
        return runtime

    def _require_connected_total_station(self, device_id: str) -> DeviceRuntimeState:
        runtime = self._require_total_station(device_id)
        if runtime.transport_status != "connected":
            raise ValueError(f"Total station client is not connected: {device_id}")
        return runtime

    async def _execute_named_total_station_command(
        self,
        runtime: DeviceRuntimeState,
        command_name: str,
        command: str,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        self.log_service.record("INFO", f"sending {command_name}", runtime.config.id)
        result = await self.send_device_command(runtime.config.id, command, timeout=timeout, await_response=True)
        self._log_named_total_station_result(runtime, command_name, result)
        result["command_name"] = command_name
        return result

    def _log_named_total_station_result(
        self,
        runtime: DeviceRuntimeState,
        command_name: str,
        result: dict[str, Any],
    ) -> None:
        command_text = result.get("last_command_sent") or runtime.last_command_sent or ""
        wire_command = ensure_rts_line_ending(command_text, runtime.config.line_ending) if command_text else ""
        command_hex = wire_command.encode("ascii", errors="ignore").hex(" ").upper() if wire_command else "-"
        response_ascii = result.get("response_ascii") or "-"
        response_hex = result.get("response_hex") or "-"
        rc = result.get("rc")
        rc_text = result.get("rc_text") or "-"
        self.log_service.record(
            "INFO",
            (
                f"{command_name} result: send_text={command_text!r} send_hex={command_hex} "
                f"response_ascii={response_ascii!r} response_hex={response_hex} rc={rc} rc_text={rc_text}"
            ),
            runtime.config.id,
        )

    @staticmethod
    def _result_success(result: dict[str, Any]) -> bool:
        return result.get("rc") == 0 and result.get("status") == "ok"

    @staticmethod
    def _reset_total_station_action_statuses(runtime: DeviceRuntimeState) -> None:
        runtime.tracking_status = "idle"
        runtime.atr_status = "idle"
        runtime.power_search_status = "idle"
        runtime.ps_window_status = "idle"

    @staticmethod
    def _ensure_total_station_action_statuses(runtime: DeviceRuntimeState) -> None:
        if runtime.tracking_status is None:
            runtime.tracking_status = "idle"
        if runtime.atr_status is None:
            runtime.atr_status = "idle"
        if runtime.power_search_status is None:
            runtime.power_search_status = "idle"
        if runtime.ps_window_status is None:
            runtime.ps_window_status = "idle"

    @staticmethod
    def _runtime_to_dict(runtime: DeviceRuntimeState) -> dict[str, Any]:
        return {
            "id": runtime.config.id,
            "name": runtime.config.name,
            "type": runtime.config.type,
            "protocol": runtime.config.protocol,
            "enabled": runtime.config.enabled,
            "online": runtime.online,
            "connection_state": runtime.connection_state,
            "data_link_status": runtime.data_link_status,
            "transport_status": runtime.transport_status,
            "protocol_status": runtime.protocol_status,
            "auth_status": runtime.auth_status,
            "auth_message": runtime.auth_message,
            "ip": runtime.config.ip,
            "port": runtime.config.port,
            "com_port": runtime.config.com_port,
            "baudrate": runtime.config.baudrate,
            "last_seen": runtime.last_seen,
            "last_error": runtime.last_error,
            "last_command_sent": runtime.last_command_sent,
            "last_response_ascii": runtime.last_response_ascii,
            "last_response_hex": runtime.last_response_hex,
            "last_rc": runtime.last_rc,
            "last_rc_message": runtime.last_rc_message,
            "tracking_status": runtime.tracking_status,
            "atr_status": runtime.atr_status,
            "power_search_status": runtime.power_search_status,
            "ps_window_status": runtime.ps_window_status,
            "latest_observation": runtime.latest_observation,
            "latest_position": runtime.latest_position,
        }

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app.models import AppServices
from app.utils.responses import api_response

router = APIRouter(prefix="/devices", tags=["devices"])


class CommandRequest(BaseModel):
    command: str
    timeout: float | None = None
    await_response: bool = True


class RawBytesRequest(BaseModel):
    hex_data: str


class AngleCommandRequest(BaseModel):
    horizontal_angle: str
    vertical_angle: str
    timeout: float | None = None


class PSWindowRequest(BaseModel):
    center_hz_deg: float
    center_v_deg: float
    range_hz_deg: float
    range_v_deg: float
    center_hz_rad: float | None = None
    center_v_rad: float | None = None
    range_hz_rad: float | None = None
    range_v_rad: float | None = None
    timeout: float | None = None


class ATRSearchRequest(BaseModel):
    hz_rad: float
    v_rad: float
    timeout: float | None = None


class TimeoutRequest(BaseModel):
    timeout: float | None = None


def _services(request: Request) -> AppServices:
    return request.app.state.services


@router.get("")
async def list_devices(request: Request) -> dict:
    services = _services(request)
    return api_response(data=services.device_manager.list_devices())


@router.get("/{device_id}")
async def get_device(device_id: str, request: Request) -> dict:
    services = _services(request)
    device = services.device_manager.get_device(device_id)
    if device is None:
        raise HTTPException(status_code=404, detail=f"Device not found: {device_id}")
    return api_response(data=device)


@router.get("/{device_id}/commands")
async def list_total_station_commands(device_id: str, request: Request) -> dict:
    services = _services(request)
    try:
        commands = services.device_manager.list_total_station_commands(device_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return api_response(data=commands)


@router.post("/{device_id}/connect")
async def connect_device(device_id: str, request: Request) -> dict:
    services = _services(request)
    if not await services.device_manager.connect_device(device_id):
        raise HTTPException(status_code=404, detail=f"Device not found: {device_id}")
    services.log_service.record("INFO", "Manual connect triggered", device_id)
    return api_response(message=f"Connect requested for {device_id}")


@router.post("/{device_id}/disconnect")
async def disconnect_device(device_id: str, request: Request) -> dict:
    services = _services(request)
    if not await services.device_manager.disconnect_device(device_id):
        raise HTTPException(status_code=404, detail=f"Device not found: {device_id}")
    services.log_service.record("INFO", "Manual disconnect triggered", device_id)
    return api_response(message=f"Disconnect requested for {device_id}")


@router.post("/{device_id}/send-command")
async def send_command(device_id: str, payload: CommandRequest, request: Request) -> dict:
    services = _services(request)
    try:
        result = await services.device_manager.send_device_command(
            device_id,
            payload.command,
            timeout=payload.timeout,
            await_response=payload.await_response,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return api_response(message=f"Command sent to {device_id}", data=result)


@router.post("/{device_id}/send-raw-bytes")
async def send_raw_bytes(device_id: str, payload: RawBytesRequest, request: Request) -> dict:
    services = _services(request)
    try:
        result = await services.device_manager.send_device_raw_bytes(device_id, payload.hex_data)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return api_response(message=f"Raw bytes sent to {device_id}", data=result)


@router.post("/{device_id}/power_search/start")
async def start_power_search(device_id: str, request: Request) -> dict:
    services = _services(request)
    try:
        result = await services.device_manager.total_station_future_action(device_id, "power_search_start")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return api_response(message=f"Power Search start invoked for {device_id}", data=result)


@router.post("/{device_id}/power_search/stop")
async def stop_power_search(device_id: str, request: Request) -> dict:
    services = _services(request)
    try:
        result = await services.device_manager.total_station_future_action(device_id, "power_search_stop")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return api_response(message=f"Power Search stop invoked for {device_id}", data=result)


@router.post("/{device_id}/atr/start")
async def start_atr(device_id: str, request: Request) -> dict:
    services = _services(request)
    try:
        result = await services.device_manager.total_station_future_action(device_id, "atr_start")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return api_response(message=f"ATR start invoked for {device_id}", data=result)


@router.post("/{device_id}/atr/stop")
async def stop_atr(device_id: str, request: Request) -> dict:
    services = _services(request)
    try:
        result = await services.device_manager.total_station_future_action(device_id, "atr_stop")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return api_response(message=f"ATR stop invoked for {device_id}", data=result)


@router.post("/{device_id}/measure-angle-distance")
async def measure_angle_distance(device_id: str, request: Request) -> dict:
    services = _services(request)
    try:
        result = await services.device_manager.total_station_future_action(device_id, "measure_angle_distance")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return api_response(message=f"Measure angle+distance invoked for {device_id}", data=result)


@router.post("/{device_id}/lock-target")
async def lock_target(device_id: str, request: Request) -> dict:
    services = _services(request)
    try:
        result = await services.device_manager.total_station_future_action(device_id, "lock_target")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return api_response(message=f"Lock Target invoked for {device_id}", data=result)


@router.post("/{device_id}/change-face")
async def change_face(device_id: str, payload: TimeoutRequest, request: Request) -> dict:
    services = _services(request)
    try:
        result = await services.device_manager.total_station_change_face(device_id, timeout=payload.timeout)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return api_response(message=f"Change Face invoked for {device_id}", data=result)


@router.post("/{device_id}/atr-search")
async def atr_search(device_id: str, payload: AngleCommandRequest, request: Request) -> dict:
    services = _services(request)
    try:
        result = await services.device_manager.total_station_atr_search(
            device_id,
            payload.horizontal_angle,
            payload.vertical_angle,
            timeout=payload.timeout,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return api_response(message=f"ATR Search invoked for {device_id}", data=result)


@router.post("/{device_id}/lock-in-track")
async def lock_in_track(device_id: str, payload: TimeoutRequest, request: Request) -> dict:
    services = _services(request)
    try:
        result = await services.device_manager.total_station_lock_in_track(device_id, timeout=payload.timeout)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return api_response(message=f"Lock In / Track invoked for {device_id}", data=result)


@router.post("/{device_id}/power-search")
async def power_search(device_id: str, payload: TimeoutRequest, request: Request) -> dict:
    services = _services(request)
    try:
        result = await services.device_manager.total_station_power_search(device_id, timeout=payload.timeout)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return api_response(message=f"Power Search invoked for {device_id}", data=result)


@router.post("/{device_id}/ps-window")
async def set_ps_window(device_id: str, payload: AngleCommandRequest, request: Request) -> dict:
    services = _services(request)
    try:
        result = await services.device_manager.total_station_set_ps_window(
            device_id,
            payload.horizontal_angle,
            payload.vertical_angle,
            timeout=payload.timeout,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return api_response(message=f"PS Window invoked for {device_id}", data=result)


@router.post("/{device_id}/ps-window-v2")
async def set_ps_window_v2(device_id: str, payload: PSWindowRequest, request: Request) -> dict:
    services = _services(request)
    try:
        result = await services.device_manager.total_station_set_ps_window_v2(
            device_id,
            payload.center_hz_deg,
            payload.center_v_deg,
            payload.range_hz_deg,
            payload.range_v_deg,
            center_hz_rad=payload.center_hz_rad,
            center_v_rad=payload.center_v_rad,
            range_hz_rad=payload.range_hz_rad,
            range_v_rad=payload.range_v_rad,
            timeout=payload.timeout,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return api_response(message=f"PS Window v2 invoked for {device_id}", data=result)


@router.post("/{device_id}/ps-execute")
async def ps_execute(device_id: str, payload: TimeoutRequest, request: Request) -> dict:
    services = _services(request)
    try:
        result = await services.device_manager.total_station_execute_ps(
            device_id,
            timeout=payload.timeout,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return api_response(message=f"PS Execute invoked for {device_id}", data=result)

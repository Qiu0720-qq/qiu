from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from app.models import AppServices
from app.utils.responses import api_response

router = APIRouter(tags=["system"])


def _services(request: Request) -> AppServices:
    return request.app.state.services


@router.get("/health")
async def health(request: Request) -> dict:
    services = _services(request)
    return api_response(
        data={
            "status": "ok",
            "server_time": services.device_manager.status_snapshot()["server_time"],
            "config_path": str(services.config_manager.config_path),
        }
    )


@router.get("/status")
async def status(request: Request) -> dict:
    services = _services(request)
    return api_response(data=services.device_manager.status_snapshot())


@router.post("/config/reload")
async def reload_config(request: Request) -> dict:
    services = _services(request)
    try:
        settings = services.config_manager.reload()
        await services.device_manager.reload_settings(settings)
        services.log_service.record("INFO", "Configuration reloaded from disk")
        return api_response(
            message="Configuration reloaded",
            data={
                "config_path": str(services.config_manager.config_path),
                "device_count": len(settings.devices),
                "note": "Server host/port and database/log file changes require process restart to fully apply.",
            },
        )
    except Exception as exc:
        services.log_service.record("ERROR", f"Configuration reload failed: {exc}")
        raise HTTPException(status_code=500, detail=f"Configuration reload failed: {exc}") from exc


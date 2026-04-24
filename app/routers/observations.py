from __future__ import annotations

from fastapi import APIRouter, Query, Request

from app.models import AppServices
from app.utils.responses import api_response

router = APIRouter(tags=["observations"])


def _services(request: Request) -> AppServices:
    return request.app.state.services


@router.get("/observations/latest")
async def latest_observations(request: Request) -> dict:
    services = _services(request)
    return api_response(data=services.device_manager.latest_observations())


@router.get("/observations")
async def list_observations(
    request: Request,
    device_id: str | None = None,
    source: str | None = None,
    limit: int = Query(50, ge=1, le=500),
) -> dict:
    services = _services(request)
    data = services.device_manager.list_observations(device_id=device_id, source=source, limit=limit)
    return api_response(data=data)


@router.get("/positions/latest")
async def latest_positions(request: Request) -> dict:
    services = _services(request)
    return api_response(data=services.device_manager.latest_positions())


from __future__ import annotations

import asyncio
import sys
from contextlib import asynccontextmanager
from pathlib import Path

try:
    import uvicorn
    from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
    from fastapi.middleware.cors import CORSMiddleware
    from fastapi.responses import FileResponse, JSONResponse
    from fastapi.staticfiles import StaticFiles

    from app.config import ConfigManager
    from app.database import Database
    from app.models import AppServices
    from app.runtime import (
        bundle_root,
        deployment_root,
        ensure_runtime_layout,
        log_bootstrap_exception,
        resolve_config_path,
        resolve_web_root,
    )
    from app.routers.devices import router as devices_router
    from app.routers.observations import router as observations_router
    from app.routers.system import router as system_router
    from app.services.broadcaster import Broadcaster
    from app.services.device_manager import DeviceManager
    from app.services.log_service import LogService, setup_logging
    from app.services.storage import StorageService
    from app.utils.responses import api_response
except ModuleNotFoundError as exc:
    deployment_root_fallback = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent
    logs_dir = deployment_root_fallback / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    message = (
        "Missing runtime dependency detected.\n"
        f"Module: {exc.name}\n"
        "Please install project dependencies first.\n"
        "Recommended command: python -m pip install -r requirements.txt"
    )
    with (logs_dir / "bootstrap.log").open("a", encoding="utf-8") as file:
        file.write(message + "\n")
    print(message, file=sys.stderr)
    raise SystemExit(1) from exc

DEPLOYMENT_ROOT = deployment_root()
BUNDLE_ROOT = bundle_root()
ensure_runtime_layout(DEPLOYMENT_ROOT, BUNDLE_ROOT)
CONFIG_PATH = resolve_config_path(DEPLOYMENT_ROOT, BUNDLE_ROOT)


def create_app(config_path: Path = CONFIG_PATH) -> FastAPI:
    config_manager = ConfigManager(
        config_path=config_path,
        deployment_root=DEPLOYMENT_ROOT,
        bundle_root=BUNDLE_ROOT,
    )
    settings = config_manager.get()
    database = Database(config_manager.resolve_path(settings.database.sqlite_path))
    database.initialize()
    logger = setup_logging(config_manager.deployment_root, settings)
    log_service = LogService(logger, database)
    storage_service = StorageService(config_manager.deployment_root, settings)

    device_manager_holder: dict[str, DeviceManager] = {}

    def snapshot_provider() -> dict:
        return device_manager_holder["manager"].status_snapshot()

    broadcaster = Broadcaster(snapshot_provider=snapshot_provider, enabled=settings.websocket.enabled)
    log_service.bind_dirty_callback(broadcaster.mark_dirty)

    device_manager = DeviceManager(
        settings=settings,
        database=database,
        log_service=log_service,
        storage_service=storage_service,
        dirty_callback=broadcaster.mark_dirty,
    )
    device_manager_holder["manager"] = device_manager

    services = AppServices(
        config_manager=config_manager,
        database=database,
        log_service=log_service,
        storage_service=storage_service,
        device_manager=device_manager,
        broadcaster=broadcaster,
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.services = services
        loop = asyncio.get_running_loop()

        def loop_exception_handler(_: object, context: dict) -> None:
            message = context.get("message", "Asyncio background exception")
            exception = context.get("exception")
            if exception:
                log_service.record("ERROR", f"{message}: {exception}")
            else:
                log_service.record("ERROR", message)

        loop.set_exception_handler(loop_exception_handler)
        await broadcaster.start()
        await device_manager.start_enabled_devices()
        log_service.record("INFO", "RTK + total station server started")
        print_startup_addresses(settings)
        try:
            yield
        finally:
            log_service.record("INFO", "Server shutting down")
            await device_manager.shutdown()
            await broadcaster.stop()
            database.close()

    app = FastAPI(
        title="RTK + Total Station Local Server",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    web_root = resolve_web_root(BUNDLE_ROOT, DEPLOYMENT_ROOT)
    app.mount("/static", StaticFiles(directory=web_root), name="static")
    app.state.services = services

    app.include_router(system_router)
    app.include_router(devices_router)
    app.include_router(observations_router)

    @app.get("/", include_in_schema=False)
    async def web_index() -> FileResponse:
        return FileResponse(web_root / "index.html")

    @app.get("/index.html", include_in_schema=False)
    async def web_index_alias() -> FileResponse:
        return FileResponse(web_root / "index.html")

    @app.websocket("/ws/realtime")
    async def realtime_socket(websocket: WebSocket) -> None:
        if not services.config_manager.get().websocket.enabled:
            await websocket.close(code=1013)
            return
        await broadcaster.register(websocket)
        try:
            while True:
                await websocket.receive_text()
        except WebSocketDisconnect:
            await broadcaster.unregister(websocket)
        except Exception:
            await broadcaster.unregister(websocket)

    @app.exception_handler(HTTPException)
    async def http_exception_handler(_: Request, exc: HTTPException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=api_response(False, str(exc.detail), None),
        )

    @app.exception_handler(Exception)
    async def generic_exception_handler(_: Request, exc: Exception) -> JSONResponse:
        log_service.record("ERROR", f"Unhandled server exception: {exc}")
        return JSONResponse(
            status_code=500,
            content=api_response(False, "Internal server error", None),
        )

    return app


try:
    app = create_app()
except Exception as exc:
    log_bootstrap_exception(DEPLOYMENT_ROOT, exc)
    raise


def main() -> None:
    services: AppServices = app.state.services  # type: ignore[attr-defined]
    settings = services.config_manager.get()
    uvicorn.run(
        app,
        host=settings.server.host,
        port=settings.server.port,
        reload=False,
        log_config=None,
    )

def print_startup_addresses(settings: object) -> None:
    host = settings.server.host  # type: ignore[attr-defined]
    port = settings.server.port  # type: ignore[attr-defined]
    browser_host = "127.0.0.1" if host in ("0.0.0.0", "::") else host
    print("")
    print("RTKServer startup summary")
    print(f"  Listen:   http://{host}:{port}")
    print(f"  HTML:     http://{browser_host}:{port}/")
    print(f"  Health:   http://{browser_host}:{port}/health")
    print(f"  WS:       ws://{browser_host}:{port}/ws/realtime")
    print(f"  Config:   {CONFIG_PATH}")
    print("")


if __name__ == "__main__":
    main()

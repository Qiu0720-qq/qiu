from __future__ import annotations

import shutil
import os
import sys
import traceback
from pathlib import Path


CONFIG_ENV_VAR = "RTK_SERVER_CONFIG"


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def source_root() -> Path:
    return Path(__file__).resolve().parent.parent


def bundle_root() -> Path:
    if is_frozen() and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS).resolve()
    return source_root()


def deployment_root() -> Path:
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return source_root()


def ensure_runtime_layout(deploy_root: Path, bundle_dir: Path) -> Path:
    for relative in ("logs", "data", "raw"):
        (deploy_root / relative).mkdir(parents=True, exist_ok=True)
    (deploy_root / "data" / "parsed").mkdir(parents=True, exist_ok=True)

    config_path = deploy_root / "config.yaml"
    config_example_path = deploy_root / "config.yaml.example"
    bundled_example = bundle_dir / "config.yaml.example"

    if not config_example_path.exists() and bundled_example.exists():
        shutil.copy2(bundled_example, config_example_path)
    if not config_path.exists():
        if config_example_path.exists():
            shutil.copy2(config_example_path, config_path)
        elif bundled_example.exists():
            shutil.copy2(bundled_example, config_path)

    return config_path


def resolve_config_path(deploy_root: Path, bundle_dir: Path) -> Path:
    override = None
    if len(sys.argv) > 1 and sys.argv[1].lower().endswith(".yaml"):
        candidate = Path(sys.argv[1])
        override = candidate if candidate.is_absolute() else (deploy_root / candidate)
        override = override.resolve()
    if override:
        return override
    env_path = None
    if CONFIG_ENV_VAR in os.environ:
        candidate = Path(os.environ[CONFIG_ENV_VAR])
        env_path = candidate if candidate.is_absolute() else (deploy_root / candidate)
        env_path = env_path.resolve()
    if env_path:
        return env_path
    return ensure_runtime_layout(deploy_root, bundle_dir)


def resolve_web_root(bundle_dir: Path, deploy_root: Path) -> Path:
    external_web = deploy_root / "web"
    if external_web.exists():
        return external_web
    bundled_web = bundle_dir / "web"
    if bundled_web.exists():
        return bundled_web
    return external_web


def log_bootstrap_exception(deploy_root: Path, exc: Exception) -> None:
    log_dir = deploy_root / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    target = log_dir / "bootstrap.log"
    with target.open("a", encoding="utf-8") as file:
        file.write("\n=== Startup Exception ===\n")
        file.write("".join(traceback.format_exception(type(exc), exc, exc.__traceback__)))

from __future__ import annotations

from typing import Any


def api_response(success: bool = True, message: str = "ok", data: Any = None) -> dict[str, Any]:
    return {"success": success, "message": message, "data": data}


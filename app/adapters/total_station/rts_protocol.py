from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class RTSCommandDefinition:
    key: str
    label: str
    command: str
    description: str


COMMON_RTS_COMMANDS: tuple[RTSCommandDefinition, ...] = (
    RTSCommandDefinition("change_face", "Change Face", "%R1Q,9028:0,0,0", "AUT_ChangeFace"),
    RTSCommandDefinition("get_instrument_name", "Get Instrument Name", "%R1Q,5004:", "CSV_GetInstrumentName"),
    RTSCommandDefinition("get_instrument_no", "Get Instrument No", "%R1Q,5003:", "CSV_GetInstrumentNo"),
    RTSCommandDefinition("check_power", "Check Power", "%R1Q,5039:", "CSV_CheckPower"),
    RTSCommandDefinition("get_angle_5", "Get Angle", "%R1Q,2107:0", "TMC_GetAngle5"),
    RTSCommandDefinition("get_angle_1", "Get Angle 1", "%R1Q,2003:0", "TMC_GetAngle1"),
    RTSCommandDefinition("measure_angle_distance", "Measure Angle+Distance", "%R1Q,17017:2", "BAP_MeasDistanceAngle"),
    RTSCommandDefinition("start_measure", "Start Measure", "%R1Q,2008:1,0", "TMC_DoMeasure start"),
    RTSCommandDefinition("stop_measure", "Stop Measure", "%R1Q,2008:3,0", "TMC_DoMeasure stop"),
    RTSCommandDefinition("get_atr_state", "Get ATR State", "%R1Q,18006:", "AUS_GetUserAtrState"),
    RTSCommandDefinition("start_atr", "Start ATR", "%R1Q,18005:1", "AUS_SetUserAtrState on"),
    RTSCommandDefinition("stop_atr", "Stop ATR", "%R1Q,18005:0", "AUS_SetUserAtrState off"),
    RTSCommandDefinition("atr_lock_in", "Lock In / Track", "%R1Q,9013:", "AUT_LockIn"),
    RTSCommandDefinition("fine_adjust", "Fine Adjust", "%R1Q,9037:0.174532925,0.174532925,0", "AUT_FineAdjust"),
    RTSCommandDefinition("start_ps", "Power Search", "%R1Q,9051:1,0", "AUT_PS_SearchNext"),
    RTSCommandDefinition("start_controller", "Start Controller", "%R1Q,6001:1", "MOT_StartController"),
    RTSCommandDefinition("stop_controller", "Stop Controller", "%R1Q,6002:0", "MOT_StopController"),
    RTSCommandDefinition("set_velocity", "Set Velocity", "%R1Q,6004:0.05,0.05", "MOT_SetVelocity"),
)


COMMON_RTS_COMMAND_MAP = {definition.key: definition for definition in COMMON_RTS_COMMANDS}

RC_CODE_MAP: dict[int, str] = {
    0: "success",
    6: "timeout error",
    20: "no permission to access",
    258: "dual-axis over-limit",
    8710: "no target found",
    20001: "communication error",
    20003: "timeout error",
}

_RC_PATTERN = re.compile(r"%R\d+P,[^:]*:(-?\d+)")


def command_catalog() -> list[dict[str, str]]:
    return [
        {
            "key": definition.key,
            "label": definition.label,
            "command": f"{definition.command}\r\n",
            "description": definition.description,
        }
        for definition in COMMON_RTS_COMMANDS
    ]


def rc_message(rc_code: int | None) -> str | None:
    if rc_code is None:
        return None
    return RC_CODE_MAP.get(rc_code, f"Unknown RC {rc_code}")


def ensure_rts_line_ending(command: str, line_ending: str) -> str:
    if command.endswith("\r\n") or command.endswith("\n") or command.endswith("\r"):
        return command
    return f"{command}{line_ending}"


def build_change_face_command() -> str:
    return COMMON_RTS_COMMAND_MAP["change_face"].command


def build_lock_in_command() -> str:
    return COMMON_RTS_COMMAND_MAP["atr_lock_in"].command


def build_power_search_command() -> str:
    return COMMON_RTS_COMMAND_MAP["start_ps"].command


def build_atr_search_command(horizontal_angle: str, vertical_angle: str) -> str:
    return f"%R1Q,9029:{horizontal_angle},{vertical_angle},0"


def build_ps_search_window_command(horizontal_angle: str, vertical_angle: str) -> str:
    # TODO: Confirm the exact AUT_PS_SearchWindow opcode and parameter semantics.
    return f"%R1Q,9052:{horizontal_angle},{vertical_angle}"


def build_ps_set_range_command(horizontal_angle: str, vertical_angle: str) -> str:
    # TODO: Confirm the exact AUT_PS_SetRange opcode and whether the protocol expects
    # min/max window values or another range encoding.
    return f"%R1Q,9053:{horizontal_angle},{vertical_angle}"


def build_ps_window_command(center_hz_rad: float, center_v_rad: float, range_hz_rad: float, range_v_rad: float, enabled: int = 1) -> str:
    """
    Build PS Window setting command (9043).

    Parameters:
        center_hz_rad: Center horizontal angle in radians
        center_v_rad: Center vertical angle in radians
        range_hz_rad: Horizontal range in radians
        range_v_rad: Vertical range in radians
        enabled: 1 to enable, 0 to disable (default 1)

    Command format: %R1Q,9043:dCenterHz,dCenterV,dRangeHz,dRangeV,bEnabled\r\n
    """
    return f"%R1Q,9043:{center_hz_rad},{center_v_rad},{range_hz_rad},{range_v_rad},{enabled}"


def build_ps_execute_command() -> str:
    """
    Build PS execute command (9052).

    Command format: %R1Q,9052:\r\n
    """
    return "%R1Q,9052:"


def decode_ascii(raw: bytes, encoding: str) -> str:
    return raw.decode(encoding, errors="replace").strip("\x00")


def hex_dump(raw: bytes) -> str:
    return raw.hex(" ").upper()


def parse_rts_response(raw: bytes, encoding: str = "utf-8") -> dict[str, Any]:
    ascii_text = decode_ascii(raw, encoding).strip()
    payload = ascii_text or raw.decode(encoding, errors="replace")
    hex_text = hex_dump(raw)
    match = _RC_PATTERN.search(payload)
    rc_code = int(match.group(1)) if match else None
    rc_text = rc_message(rc_code)
    success = rc_code == 0 if rc_code is not None else None
    return {
        "ascii": payload,
        "hex": hex_text,
        "rc": rc_code,
        "rc_text": rc_text,
        "success": success,
    }

from __future__ import annotations

import asyncio
from typing import Any, Mapping

from app.adapters.total_station.base import BaseTotalStationAdapter
from app.utils.time import normalize_timestamp

KNOWN_NUMERIC_FIELDS = {
    "horizontal_angle",
    "vertical_angle",
    "slope_distance",
    "prism_constant",
    "instrument_station_x",
    "instrument_station_y",
    "instrument_station_z",
    "target_x",
    "target_y",
    "target_z",
}


def parse_generic_ascii_line(line: str, parse_rules: Mapping[str, Any]) -> dict[str, Any]:
    if not line.strip():
        raise ValueError("Empty ASCII payload")
    delimiter = str(parse_rules.get("delimiter", ","))
    mode = str(parse_rules.get("mode", "key_value"))
    field_map = dict(parse_rules.get("field_map", {}))
    numeric_fields = KNOWN_NUMERIC_FIELDS | set(parse_rules.get("numeric_fields", []))

    if mode == "key_value":
        key_value_separator = str(parse_rules.get("kv_separator", "="))
        raw_data: dict[str, str] = {}
        for part in line.split(delimiter):
            if key_value_separator not in part:
                raise ValueError(f"Malformed key/value segment: {part}")
            raw_key, raw_value = part.split(key_value_separator, 1)
            raw_data[raw_key.strip()] = raw_value.strip()
    elif mode == "positional":
        fields = list(parse_rules.get("fields", []))
        parts = [item.strip() for item in line.split(delimiter)]
        if not fields:
            raise ValueError("Positional mode requires parse_rules.fields")
        if len(parts) < len(fields):
            raise ValueError("ASCII payload has fewer fields than expected")
        raw_data = {fields[index]: parts[index] for index in range(len(fields))}
    else:
        raise ValueError(f"Unsupported parse mode: {mode}")

    parsed: dict[str, Any] = {}
    for raw_key, raw_value in raw_data.items():
        key = field_map.get(raw_key, raw_key)
        if key == "timestamp":
            parsed[key] = normalize_timestamp(raw_value)
        elif key in numeric_fields:
            parsed[key] = float(raw_value)
        else:
            parsed[key] = raw_value

    parsed.setdefault("timestamp", normalize_timestamp(None))
    return parsed


class GenericASCIIAdapter(BaseTotalStationAdapter):
    async def stop(self) -> None:
        await super().stop()
        if self._writer:
            self._writer.close()

    async def run(self) -> None:
        while not self.stopped:
            writer: asyncio.StreamWriter | None = None
            retrying = False
            try:
                await self.emit_status(False, "Connecting to total station", connection_state="connecting")
                await self.log(
                    "INFO",
                    f"Connecting to total station {self.device.ip}:{self.device.port} with generic ASCII adapter",
                )
                reader, writer = await asyncio.wait_for(
                    asyncio.open_connection(self.device.ip, self.device.port),
                    timeout=self.device.timeout,
                )
                self._reader = reader
                self._writer = writer
                await self.emit_status(True, "Connected to total station", connection_state="connected")
                for command in self.device.startup_commands:
                    await self.send_command(command)
                    await self.log("INFO", f"Total station startup command sent: {command}")
                while not self.stopped:
                    raw = await asyncio.wait_for(reader.readline(), timeout=self.device.timeout)
                    if not raw:
                        raise ConnectionError("Total station connection closed by peer")
                    line = raw.decode("utf-8", errors="ignore").strip()
                    if not line:
                        continue
                    try:
                        parsed = parse_generic_ascii_line(line, self.device.parse_rules)
                        timestamp = parsed.get("timestamp")
                        parsed["device_id"] = self.device.id
                        parsed["source"] = self.source
                        await self.log("INFO", f"Total station raw message received: {line}")
                        await self.emit_observation(line, parsed, timestamp=timestamp)
                    except Exception as exc:
                        await self.log("WARNING", f"Invalid total station payload skipped: {exc}; raw={line}")
                        await self.emit_observation(
                            line,
                            {"device_id": self.device.id, "source": self.source, "error": str(exc)},
                            status="invalid",
                        )
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                retrying = True
                await self.emit_status(False, "Total station retrying", str(exc), connection_state="retrying")
                await self.log("ERROR", f"Total station adapter error: {exc}")
                await self.sleep_or_stop(self.device.reconnect_interval)
            finally:
                if writer:
                    try:
                        writer.close()
                        await writer.wait_closed()
                    except Exception:
                        pass
                self._reader = None
                self._writer = None
                if self.stopped:
                    await self.emit_status(False, "Total station disconnected", connection_state="disconnected")
                elif not retrying:
                    await self.emit_status(False, "Total station disconnected", connection_state="disconnected")

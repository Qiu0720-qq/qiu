from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

from app.utils.time import combine_utc_date_and_hms


class NMEAParseError(ValueError):
    """Raised when a NMEA sentence cannot be parsed."""


FIX_QUALITY_MAP = {
    0: "invalid",
    1: "gps_fix",
    2: "dgps_fix",
    4: "rtk_fixed",
    5: "rtk_float",
    6: "estimated",
}


def parse_nmea_sentence(sentence: str, date_context: date | None = None) -> dict[str, Any]:
    if not sentence:
        raise NMEAParseError("Empty NMEA sentence")
    sentence = sentence.strip()
    if not sentence.startswith("$"):
        raise NMEAParseError("Sentence does not start with '$'")
    sentence_without_checksum = sentence.split("*", 1)[0]
    parts = sentence_without_checksum.split(",")
    if not parts or len(parts[0]) < 6:
        raise NMEAParseError("Invalid sentence header")

    sentence_type = parts[0][-3:]
    parser = {
        "GGA": _parse_gga,
        "RMC": _parse_rmc,
        "GSV": _parse_gsv,
        "GSA": _parse_gsa,
        "GST": _parse_gst,
        "VTG": _parse_vtg,
        "ZDA": _parse_zda,
    }.get(sentence_type)
    if parser is None:
        raise NMEAParseError(f"Unsupported sentence type: {sentence_type}")
    result = parser(parts, date_context=date_context)
    result["sentence_type"] = sentence_type
    return result


def _parse_gga(parts: list[str], date_context: date | None = None) -> dict[str, Any]:
    if len(parts) < 10:
        raise NMEAParseError("Incomplete GGA sentence")
    quality = _to_int(parts[6], default=0)
    satellites = _to_int(parts[7], default=0)
    hdop = _to_float(parts[8])
    altitude = _to_float(parts[9])
    geoid_sep = _to_float(parts[11]) if len(parts) > 11 else None
    base_date = date_context or datetime.now(timezone.utc).date()
    timestamp = combine_utc_date_and_hms(base_date, parts[1]) if parts[1] else None
    data = {
        "timestamp": timestamp,
        "latitude": _parse_lat_lon(parts[2], parts[3]),
        "longitude": _parse_lat_lon(parts[4], parts[5], is_longitude=True),
        "altitude": altitude,
        "ellipsoidal_height": altitude + geoid_sep if altitude is not None and geoid_sep is not None else altitude,
        "fix_type": FIX_QUALITY_MAP.get(quality, "unknown"),
        "num_satellites": satellites,
        "hdop": hdop,
        "quality": quality,
    }
    return _compact_dict(data)


def _parse_rmc(parts: list[str], date_context: date | None = None) -> dict[str, Any]:
    if len(parts) < 10:
        raise NMEAParseError("Incomplete RMC sentence")
    timestamp = None
    resolved_date = date_context
    if parts[9]:
        resolved_date = datetime.strptime(parts[9], "%d%m%y").date()
    if parts[1] and resolved_date:
        timestamp = combine_utc_date_and_hms(resolved_date, parts[1])
    speed_knots = _to_float(parts[7])
    data = {
        "timestamp": timestamp,
        "date_context": resolved_date,
        "latitude": _parse_lat_lon(parts[3], parts[4]),
        "longitude": _parse_lat_lon(parts[5], parts[6], is_longitude=True),
        "speed": round(speed_knots * 0.514444, 4) if speed_knots is not None else None,
        "speed_knots": speed_knots,
        "track_angle": _to_float(parts[8]),
        "quality": "active" if parts[2] == "A" else "void",
    }
    return _compact_dict(data)


def _parse_gst(parts: list[str], date_context: date | None = None) -> dict[str, Any]:
    if len(parts) < 9:
        raise NMEAParseError("Incomplete GST sentence")
    base_date = date_context or datetime.now(timezone.utc).date()
    timestamp = combine_utc_date_and_hms(base_date, parts[1]) if parts[1] else None
    data = {
        "timestamp": timestamp,
        "rms": _to_float(parts[2]),
        "std_dev_major": _to_float(parts[3]),
        "std_dev_minor": _to_float(parts[4]),
        "orientation": _to_float(parts[5]),
        "std_dev_latitude": _to_float(parts[6]),
        "std_dev_longitude": _to_float(parts[7]),
        "std_dev_height": _to_float(parts[8]),
    }
    return _compact_dict(data)


def _parse_gsv(parts: list[str], date_context: date | None = None) -> dict[str, Any]:
    if len(parts) < 4:
        raise NMEAParseError("Incomplete GSV sentence")
    satellites_in_view = _to_int(parts[3])
    tracked_satellites: list[dict[str, Any]] = []
    for start in range(4, len(parts), 4):
        if start + 3 >= len(parts):
            break
        prn = _to_int(parts[start])
        elevation = _to_int(parts[start + 1])
        azimuth = _to_int(parts[start + 2])
        snr = _to_int(parts[start + 3])
        if prn is None:
            continue
        tracked_satellites.append(
            _compact_dict(
                {
                    "prn": prn,
                    "elevation": elevation,
                    "azimuth": azimuth,
                    "snr": snr,
                }
            )
        )
    return _compact_dict(
        {
            "gsv_total_sentences": _to_int(parts[1]),
            "gsv_sentence_index": _to_int(parts[2]),
            "satellites_in_view": satellites_in_view,
            "tracked_satellites": tracked_satellites or None,
        }
    )


def _parse_gsa(parts: list[str], date_context: date | None = None) -> dict[str, Any]:
    if len(parts) < 17:
        raise NMEAParseError("Incomplete GSA sentence")
    used_satellites = [_to_int(value) for value in parts[3:15] if _to_int(value) is not None]
    fix_mode = {
        1: "single",
        2: "2d",
        3: "3d",
    }.get(_to_int(parts[2], default=1), "unknown")
    return _compact_dict(
        {
            "selection_mode": parts[1] or None,
            "fix_mode": fix_mode,
            "used_satellites": used_satellites or None,
            "pdop": _to_float(parts[15]),
            "hdop": _to_float(parts[16]),
            "vdop": _to_float(parts[17]) if len(parts) > 17 else None,
        }
    )


def _parse_vtg(parts: list[str], date_context: date | None = None) -> dict[str, Any]:
    if len(parts) < 9:
        raise NMEAParseError("Incomplete VTG sentence")
    speed_kmh = _to_float(parts[7])
    speed_mps = round(speed_kmh / 3.6, 4) if speed_kmh is not None else None
    data = {
        "track_angle": _to_float(parts[1]),
        "track_angle_magnetic": _to_float(parts[3]),
        "speed": speed_mps,
        "speed_kmh": speed_kmh,
    }
    return _compact_dict(data)


def _parse_zda(parts: list[str], date_context: date | None = None) -> dict[str, Any]:
    if len(parts) < 5:
        raise NMEAParseError("Incomplete ZDA sentence")
    if not parts[1] or not parts[2] or not parts[3] or not parts[4]:
        raise NMEAParseError("ZDA sentence missing date/time fields")
    resolved_date = date(int(parts[4]), int(parts[3]), int(parts[2]))
    timestamp = combine_utc_date_and_hms(resolved_date, parts[1])
    return {
        "timestamp": timestamp,
        "date_context": resolved_date,
        "local_zone_hours": _to_int(parts[5]) if len(parts) > 5 else None,
        "local_zone_minutes": _to_int(parts[6]) if len(parts) > 6 else None,
    }


def _parse_lat_lon(value: str, hemisphere: str, is_longitude: bool = False) -> float | None:
    if not value:
        return None
    degree_digits = 3 if is_longitude else 2
    degrees = float(value[:degree_digits])
    minutes = float(value[degree_digits:])
    decimal = degrees + minutes / 60.0
    if hemisphere in ("S", "W"):
        decimal *= -1
    return round(decimal, 9)


def _to_float(value: str, default: float | None = None) -> float | None:
    try:
        return float(value) if value not in ("", None) else default
    except (TypeError, ValueError):
        return default


def _to_int(value: str, default: int | None = None) -> int | None:
    try:
        return int(value) if value not in ("", None) else default
    except (TypeError, ValueError):
        return default


def _compact_dict(data: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in data.items() if value is not None}

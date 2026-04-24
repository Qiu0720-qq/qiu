from __future__ import annotations

from datetime import date, datetime, time, timezone


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def combine_utc_date_and_hms(base_date: date, hms_value: str) -> str:
    hour = int(hms_value[0:2] or 0)
    minute = int(hms_value[2:4] or 0)
    second = float(hms_value[4:] or 0)
    whole_second = int(second)
    microsecond = int((second - whole_second) * 1_000_000)
    combined = datetime.combine(
        base_date,
        time(hour=hour, minute=minute, second=whole_second, microsecond=microsecond, tzinfo=timezone.utc),
    )
    return combined.isoformat()


def normalize_timestamp(value: str | None) -> str:
    if not value:
        return utc_now_iso()
    candidate = value.strip()
    if candidate.endswith("Z"):
        candidate = candidate[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(candidate)
    except ValueError:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y/%m/%d %H:%M:%S"):
            try:
                parsed = datetime.strptime(candidate, fmt).replace(tzinfo=timezone.utc)
                break
            except ValueError:
                continue
        else:
            return utc_now_iso()
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).replace(microsecond=0).isoformat()

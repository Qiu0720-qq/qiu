from app.adapters.total_station.generic_ascii_adapter import parse_generic_ascii_line


def test_parse_key_value_ascii_line() -> None:
    rules = {
        "mode": "key_value",
        "delimiter": ",",
        "kv_separator": "=",
        "field_map": {
            "ts": "timestamp",
            "ha": "horizontal_angle",
            "va": "vertical_angle",
            "sd": "slope_distance",
            "tx": "target_x",
            "ty": "target_y",
            "tz": "target_z",
        },
    }
    result = parse_generic_ascii_line(
        "ts=2026-04-15T08:00:00Z,ha=123.4,va=89.9,sd=18.2,tx=1000.1,ty=2000.2,tz=50.3",
        rules,
    )
    assert result["horizontal_angle"] == 123.4
    assert result["slope_distance"] == 18.2
    assert result["target_x"] == 1000.1


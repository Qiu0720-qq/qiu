from app.adapters.total_station.rts_protocol import (
    build_change_face_command,
    build_lock_in_command,
    build_power_search_command,
    ensure_rts_line_ending,
    parse_rts_response,
    rc_message,
)


def test_parse_rts_response_extracts_rc() -> None:
    result = parse_rts_response(b"%R1P,0,0:0,InstrumentName\r\n")
    assert result["rc"] == 0
    assert result["rc_text"] == "success"
    assert result["success"] is True


def test_unknown_rc_message_is_human_readable() -> None:
    assert rc_message(99999) == "Unknown RC 99999"


def test_ensure_rts_line_ending_only_appends_once() -> None:
    assert ensure_rts_line_ending("%R1Q,5004:", "\r\n") == "%R1Q,5004:\r\n"
    assert ensure_rts_line_ending("%R1Q,5004:\r\n", "\r\n") == "%R1Q,5004:\r\n"


def test_named_rts_commands_have_expected_raw_templates() -> None:
    assert build_change_face_command() == "%R1Q,9028:0,0,0"
    assert build_lock_in_command() == "%R1Q,9013:"
    assert build_power_search_command() == "%R1Q,9051:1,0"

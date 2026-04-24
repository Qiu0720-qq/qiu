from datetime import date

from app.adapters.rtk.parser import parse_nmea_sentence
from app.utils.polycrc32 import polycrc32_hex


def test_parse_gga_sentence() -> None:
    result = parse_nmea_sentence(
        "$GPGGA,123519,4807.038,N,01131.000,E,4,12,0.8,545.4,M,46.9,M,,*47",
        date_context=date(2026, 4, 15),
    )
    assert result["sentence_type"] == "GGA"
    assert result["fix_type"] == "rtk_fixed"
    assert result["num_satellites"] == 12
    assert result["latitude"] == 48.1173
    assert result["longitude"] == 11.516666667


def test_parse_rmc_sentence() -> None:
    result = parse_nmea_sentence(
        "$GPRMC,123519,A,4807.038,N,01131.000,E,1.20,84.4,150426,,,A*68",
    )
    assert result["sentence_type"] == "RMC"
    assert result["quality"] == "active"
    assert result["track_angle"] == 84.4
    assert result["speed"] > 0


def test_parse_zda_sentence() -> None:
    result = parse_nmea_sentence("$GPZDA,201530.00,04,07,2002,00,00*60")
    assert result["sentence_type"] == "ZDA"
    assert result["date_context"].isoformat() == "2002-07-04"
    assert result["timestamp"].startswith("2002-07-04T20:15:30")


def test_parse_gsv_and_gsa_sentence() -> None:
    gsv = parse_nmea_sentence("$GPGSV,2,1,08,01,40,083,41,02,17,308,38,03,09,120,35,04,65,240,44*70")
    gsa = parse_nmea_sentence("$GPGSA,A,3,01,02,03,04,05,06,07,08,,,,,1.8,0.9,1.2*30")
    assert gsv["sentence_type"] == "GSV"
    assert gsv["satellites_in_view"] == 8
    assert len(gsv["tracked_satellites"]) == 4
    assert gsa["sentence_type"] == "GSA"
    assert gsa["fix_mode"] == "3d"
    assert gsa["hdop"] == 0.9


def test_polycrc32_hex_is_stable() -> None:
    assert polycrc32_hex("A8:41:F4:F2:5C:86") == polycrc32_hex("a8:41:f4:f2:5c:86")

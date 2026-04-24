from __future__ import annotations

import argparse
import math
import socket
import time
from datetime import datetime, timezone


def nmea_checksum(sentence: str) -> str:
    checksum = 0
    for char in sentence:
        checksum ^= ord(char)
    return f"{checksum:02X}"


def wrap_nmea(payload: str) -> str:
    return f"${payload}*{nmea_checksum(payload)}"


def decimal_to_nmea_lat(latitude: float) -> tuple[str, str]:
    hemisphere = "N" if latitude >= 0 else "S"
    value = abs(latitude)
    degrees = int(value)
    minutes = (value - degrees) * 60
    return f"{degrees:02d}{minutes:07.4f}", hemisphere


def decimal_to_nmea_lon(longitude: float) -> tuple[str, str]:
    hemisphere = "E" if longitude >= 0 else "W"
    value = abs(longitude)
    degrees = int(value)
    minutes = (value - degrees) * 60
    return f"{degrees:03d}{minutes:07.4f}", hemisphere


def build_sentences(sequence: int) -> list[str]:
    now = datetime.now(timezone.utc)
    time_text = now.strftime("%H%M%S.00")
    date_text = now.strftime("%d%m%y")
    latitude = 31.2304 + math.sin(sequence / 20) * 0.0002
    longitude = 121.4737 + math.cos(sequence / 20) * 0.0002
    altitude = 12.5 + math.sin(sequence / 15) * 0.3
    speed_knots = 0.5 + abs(math.sin(sequence / 18)) * 0.4
    track = (sequence * 7) % 360

    lat_text, lat_hemi = decimal_to_nmea_lat(latitude)
    lon_text, lon_hemi = decimal_to_nmea_lon(longitude)

    gga = wrap_nmea(
        f"GPGGA,{time_text},{lat_text},{lat_hemi},{lon_text},{lon_hemi},4,18,0.7,{altitude:.2f},M,15.2,M,,"
    )
    rmc = wrap_nmea(
        f"GPRMC,{time_text},A,{lat_text},{lat_hemi},{lon_text},{lon_hemi},{speed_knots:.2f},{track:.2f},{date_text},,,A"
    )
    gst = wrap_nmea(f"GPGST,{time_text},0.9,0.6,0.4,45.0,0.3,0.3,0.7")
    vtg = wrap_nmea(f"GPVTG,{track:.2f},T,,M,{speed_knots:.2f},N,{speed_knots * 1.852:.2f},K")
    return [gga, rmc, gst, vtg]


def main() -> None:
    parser = argparse.ArgumentParser(description="RTK UDP simulator")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=9001)
    parser.add_argument("--interval", type=float, default=1.0)
    args = parser.parse_args()

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sequence = 0
    print(f"Sending RTK NMEA to udp://{args.host}:{args.port}")
    try:
        while True:
            payload = "\n".join(build_sentences(sequence)) + "\n"
            sock.sendto(payload.encode("utf-8"), (args.host, args.port))
            print(payload.strip())
            sequence += 1
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("RTK simulator stopped.")
    finally:
        sock.close()


if __name__ == "__main__":
    main()


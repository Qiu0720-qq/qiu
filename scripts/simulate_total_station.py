from __future__ import annotations

import argparse
import asyncio
import math
from datetime import datetime, timezone


def build_ascii_line(sequence: int) -> str:
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    horizontal_angle = (120 + sequence * 1.7) % 360
    vertical_angle = 89.5 + math.sin(sequence / 12) * 0.4
    slope_distance = 18.2 + math.sin(sequence / 9) * 0.12
    instrument_x = 1000.0
    instrument_y = 2000.0
    instrument_z = 50.0
    target_x = instrument_x + math.cos(sequence / 10) * 5
    target_y = instrument_y + math.sin(sequence / 10) * 5
    target_z = instrument_z + 1.5 + math.sin(sequence / 8) * 0.2

    return (
        f"ts={now},ha={horizontal_angle:.4f},va={vertical_angle:.4f},sd={slope_distance:.4f},"
        f"pc=0.0000,tid=PRISM-01,ix={instrument_x:.4f},iy={instrument_y:.4f},iz={instrument_z:.4f},"
        f"tx={target_x:.4f},ty={target_y:.4f},tz={target_z:.4f}"
    )


async def read_commands(reader: asyncio.StreamReader) -> None:
    while True:
        line = await reader.readline()
        if not line:
            return
        print(f"[sim] received command: {line.decode().strip()}")


async def handle_client(
    reader: asyncio.StreamReader,
    writer: asyncio.StreamWriter,
    interval: float,
) -> None:
    peer = writer.get_extra_info("peername")
    print(f"[sim] client connected: {peer}")
    command_task = asyncio.create_task(read_commands(reader))
    sequence = 0
    try:
        while True:
            line = build_ascii_line(sequence)
            writer.write((line + "\n").encode("utf-8"))
            await writer.drain()
            print(f"[sim] sent: {line}")
            sequence += 1
            await asyncio.sleep(interval)
    except (ConnectionResetError, BrokenPipeError):
        print(f"[sim] client disconnected: {peer}")
    finally:
        command_task.cancel()
        try:
            await command_task
        except asyncio.CancelledError:
            pass
        writer.close()
        await writer.wait_closed()


async def async_main(host: str, port: int, interval: float) -> None:
    server = await asyncio.start_server(
        lambda reader, writer: handle_client(reader, writer, interval),
        host,
        port,
    )
    sockets = ", ".join(str(sock.getsockname()) for sock in server.sockets or [])
    print(f"Serving generic total station simulator on {sockets}")
    async with server:
        await server.serve_forever()


def main() -> None:
    parser = argparse.ArgumentParser(description="Generic total station TCP simulator")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=9101)
    parser.add_argument("--interval", type=float, default=1.0)
    args = parser.parse_args()

    try:
        asyncio.run(async_main(args.host, args.port, args.interval))
    except KeyboardInterrupt:
        print("Total station simulator stopped.")


if __name__ == "__main__":
    main()


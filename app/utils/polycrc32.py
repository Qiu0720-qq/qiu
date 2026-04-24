from __future__ import annotations

import binascii


def normalize_bt_mac(bt_mac: str) -> str:
    return bt_mac.strip().upper()


def polycrc32_hex(bt_mac: str) -> str:
    """Return the CRC32 authentication token used by the RTK BT VERSION command.

    The current implementation uses the normalized MAC string as ASCII input and
    returns an uppercase 8-character hexadecimal CRC32.
    """

    normalized = normalize_bt_mac(bt_mac)
    value = binascii.crc32(normalized.encode("ascii")) & 0xFFFFFFFF
    return f"{value:08X}"

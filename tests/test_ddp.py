"""DDP packets match the layout WLED already receives from the album-art service."""

from __future__ import annotations

import struct

from provider.ddp import build_ddp_packets, persist_payloads

_HEADER = struct.Struct("!BBBBLH")


def test_one_pixel_is_one_pushed_packet() -> None:
    """A single pixel is pushed immediately."""
    packet = build_ddp_packets(bytes((1, 2, 3)), 1, 1)[0]
    flags, sequence, data_type, dest, offset, length = _HEADER.unpack(packet[:10])
    assert (flags, sequence, data_type, dest, offset, length) == (0x41, 0, 0x0B, 1, 0, 3)
    assert packet[10:] == bytes((1, 2, 3))


def test_the_last_packet_is_the_one_that_pushes() -> None:
    """Packets stay under 480 pixels, and only the last one asks WLED to show the frame."""
    rgb = bytes(481 * 3)
    packets = build_ddp_packets(rgb, 481, 1)
    assert len(packets) == 2
    first = _HEADER.unpack(packets[0][:10])
    second = _HEADER.unpack(packets[1][:10])
    assert first[0] == 0x40
    assert first[4] == 0
    assert first[5] == 480 * 3
    assert second[0] == 0x41
    assert second[1] == 1
    assert second[4] == 480 * 3
    assert second[5] == 3


def test_fallback_write_is_split_so_each_request_stays_small() -> None:
    """The first HTTP write selects the solid effect. Later writes continue by pixel index."""
    rgb = bytes(channel for index in range(300) for channel in (index % 256, 0, 0))
    first, second = persist_payloads(rgb, segment=2)
    assert first["on"] is True
    assert first["seg"][0]["id"] == 2
    assert first["seg"][0]["fx"] == 0
    assert first["seg"][0]["i"][0] == "000000"
    assert len(first["seg"][0]["i"]) == 256
    assert second["seg"][0]["i"][0] == 256
    assert len(second["seg"][0]["i"]) == 45

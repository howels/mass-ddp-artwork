"""The plugin's artwork client is a display player of the local Music Assistant server."""

from __future__ import annotations

import asyncio
import socket
import sys
from pathlib import Path

import pytest

pytest.importorskip("music_assistant.testing")

from PIL import Image
from music_assistant_models.enums import PlayerType

from music_assistant.testing import full_mass_context

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))


async def _wait_for(condition: object, timeout: float = 20.0) -> None:
    """Wait until a condition holds."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while loop.time() < deadline:
        if condition():  # type: ignore[operator]
            return
        await asyncio.sleep(0.05)
    raise TimeoutError("condition not met")


async def test_the_artwork_client_is_a_display_player_and_sends_ddp(tmp_path: Path) -> None:
    """
    A booted server accepts the plugin's client as a display player.

    Pushing album art on that client's group produces one DDP frame.
    """
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", 0))
    sock.setblocking(False)
    port = sock.getsockname()[1]
    try:
        async with full_mass_context(tmp_path, dev_providers_paths=(_ROOT,)) as mass:
            sendspin = mass.get_provider("sendspin")
            assert sendspin is not None
            url = mass.webserver.internal_sendspin_url
            assert url is not None
            await mass.config._create_provider_instance(  # noqa: SLF001
                "ddp_artwork",
                {
                    "host": "127.0.0.1",
                    "port": port,
                    "width": 2,
                    "height": 2,
                    "segment": 0,
                    "server_url": url,
                    "output_enabled": True,
                    "gamma": 1,
                    "refresh_seconds": 60,
                },
            )

            def client() -> object | None:
                return next(
                    (
                        item
                        for item in sendspin.server_api.connected_clients
                        if item.name == "DDP Artwork"
                    ),
                    None,
                )

            await _wait_for(lambda: client() is not None)
            connected = client()
            assert connected is not None

            def protocol() -> object | None:
                found = sendspin.get_protocol(connected.client_id)
                if found is None or found.player is None:
                    return None
                return found

            await _wait_for(lambda: protocol() is not None)
            player = protocol()
            assert player is not None
            assert player.type == PlayerType.DISPLAY
            assert player.player.type == PlayerType.DISPLAY

            role = connected.group.group_role("artwork")
            assert role is not None
            image = Image.new("RGB", (4, 4), (255, 0, 0))
            packet = b""
            loop = asyncio.get_running_loop()
            for _ in range(10):
                await role.set_album_artwork(image)
                try:
                    packet = await asyncio.wait_for(loop.sock_recv(sock, 2048), 1)
                except TimeoutError:
                    continue
                break
            else:
                raise AssertionError("no DDP packet from the display player")
    finally:
        sock.close()
    # JPEG is lossy, so a pure red pixel is not byte-exact after the round trip.
    assert packet[0] == 0x41
    assert len(packet) == 22
    for offset in range(10, 22, 3):
        red, green, blue = packet[offset : offset + 3]
        assert red > 200
        assert green < 30
        assert blue < 30

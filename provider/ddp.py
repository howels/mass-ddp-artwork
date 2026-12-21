"""Send one RGB24 frame to a DDP matrix, and optionally hold a WLED controller."""

from __future__ import annotations

import asyncio
import logging
import socket
import struct
import time
from collections.abc import Callable
from contextlib import suppress
from typing import TYPE_CHECKING, Any

from .constants import (
    DDP_MAX_PIXELS_PER_PACKET,
    PERSIST_CHUNK_PIXELS,
    PREPARE_INTERVAL_SECONDS,
)

if TYPE_CHECKING:
    from aiohttp import ClientSession

    from .settings import PanelSettings

logger = logging.getLogger(__name__)

_DDP_VERSION = 0x40
_DDP_PUSH = 0x01
_DDP_RGB24 = 0x0B
_DDP_DEVICE = 0x01
_HEADER = struct.Struct("!BBBBLH")


def build_ddp_packets(rgb: bytes, width: int, height: int) -> list[bytes]:
    """
    Split an RGB24 frame into DDP packets of at most 480 pixels.

    The last packet carries the push flag. Earlier packets do not, so the panel
    waits until the frame is complete before showing it.

    :param rgb: Row-major RGB24 pixels.
    :param width: Frame width in pixels.
    :param height: Frame height in pixels.
    :raises ValueError: The buffer is not ``width * height * 3`` bytes.
    """
    expected = width * height * 3
    if len(rgb) != expected:
        raise ValueError(f"RGB buffer is {len(rgb)} bytes, expected {expected}.")
    pixels = width * height
    packets: list[bytes] = []
    packet_count = max(1, (pixels + DDP_MAX_PIXELS_PER_PACKET - 1) // DDP_MAX_PIXELS_PER_PACKET)
    for index in range(packet_count):
        start = index * DDP_MAX_PIXELS_PER_PACKET
        stop = min(start + DDP_MAX_PIXELS_PER_PACKET, pixels)
        push = index == packet_count - 1
        flags = _DDP_VERSION | (_DDP_PUSH if push else 0)
        chunk = rgb[start * 3 : stop * 3]
        header = _HEADER.pack(flags, index & 0xFF, _DDP_RGB24, _DDP_DEVICE, start * 3, len(chunk))
        packets.append(header + chunk)
    return packets


def persist_payloads(rgb: bytes, segment: int) -> list[dict[str, Any]]:
    """
    Build the WLED state requests that write a frame into a segment.

    The first request turns the light on and selects the solid effect. Later
    requests continue from a pixel index, because one request cannot carry a
    whole matrix.

    :param rgb: Row-major RGB24 pixels.
    :param segment: WLED segment id.
    """
    count = len(rgb) // 3
    payloads: list[dict[str, Any]] = []
    for start in range(0, count, PERSIST_CHUNK_PIXELS):
        stop = min(start + PERSIST_CHUNK_PIXELS, count)
        colors = [rgb[index * 3 : index * 3 + 3].hex().upper() for index in range(start, stop)]
        if start == 0:
            payloads.append({"on": True, "seg": [{"id": segment, "fx": 0, "i": colors}]})
        else:
            payloads.append({"seg": [{"id": segment, "i": [start, *colors]}]})
    return payloads


class PanelDisplay:
    """Unicast DDP to one matrix. A WLED controller can also be held in live mode."""

    def __init__(self, session: ClientSession, settings: PanelSettings) -> None:
        """
        Bind the display to an HTTP session and the current panel settings.

        :param session: Shared HTTP session. The display does not close it.
        :param settings: Host, size, and segment.
        """
        self._session = session
        self._settings = settings
        self._lock = asyncio.Lock()
        self._held = False
        self._hold_attempted = 0.0
        self._epoch = 0
        self._hold_task: asyncio.Task[None] | None = None
        self._socket: socket.socket | None = None
        self._address: tuple[str, int] | None = None

    def update_settings(self, settings: PanelSettings) -> None:
        """Use new settings for the next send. A host change resolves the address again."""
        if settings.host != self._settings.host or settings.port != self._settings.port:
            self._address = None
            self._close_socket()
        self._settings = settings

    async def show(self, rgb: bytes, still_current: Callable[[], bool] | None = None) -> None:
        """
        Send one frame over DDP.

        The WLED live-mode request runs after the packets, at most once a minute,
        and a matrix with no HTTP API still gets the frame.

        :param rgb: Row-major RGB24 pixels.
        :param still_current: When given, the frame is sent only while this returns true.
        """
        current = still_current or (lambda: True)
        async with self._lock:
            if not self._settings.output_enabled or not current():
                return
            await self._send(rgb)
            now = time.monotonic()
            if self._held or now - self._hold_attempted < PREPARE_INTERVAL_SECONDS:
                return
            if self._hold_task is not None and not self._hold_task.done():
                return
            self._hold_attempted = now
            self._hold_task = asyncio.create_task(self._try_hold(rgb, self._epoch, current))

    async def clear(self) -> None:
        """Release a WLED live-mode hold, when one was taken."""
        await self._drop_hold()

    async def release_if_disabled(self) -> None:
        """Release the hold after output was turned off, unless it was turned on again."""
        async with self._lock:
            if self._settings.output_enabled:
                return
        await self._drop_hold()

    async def close(self) -> None:
        """Release a hold and close the UDP socket."""
        await self.clear()
        self._close_socket()

    async def _drop_hold(self) -> None:
        """Cancel an in-flight hold and post live mode off when a hold is outstanding."""
        async with self._lock:
            self._epoch += 1
            task = self._hold_task
        if task is not None and not task.done():
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        async with self._lock:
            if self._held:
                await self._release_locked()

    async def _try_hold(
        self,
        rgb: bytes,
        epoch: int,
        still_current: Callable[[], bool],
    ) -> None:
        """Ask WLED to hold the frame. A refusal falls back to writing the segment."""
        try:
            held = await self._set_live(True)
        except asyncio.CancelledError:
            raise
        async with self._lock:
            if held:
                self._held = True
                if self._hold_is_stale(epoch, still_current):
                    await self._release_locked()
                return
            if self._hold_is_stale(epoch, still_current):
                return
        await self._persist(rgb)

    def _hold_is_stale(self, epoch: int, still_current: Callable[[], bool]) -> bool:
        """Return whether the frame this hold belongs to should no longer be held."""
        return epoch != self._epoch or not self._settings.output_enabled or not still_current()

    async def _release_locked(self) -> None:
        """Post live mode off. Caller holds the display lock, and a hold is outstanding."""
        if await self._set_live(False):
            self._held = False

    async def _set_live(self, live: bool) -> bool:
        """Post the live-mode flag. The first enable also turns the controller on."""
        payload: dict[str, Any] = {"live": live}
        if live:
            # WLED multiplies realtime pixels by its own brightness. A panel left
            # at a low brightness shows the cover as black. The plugin brightness
            # already scales the pixels, so the controller is set to full.
            payload["on"] = True
            payload["bri"] = 255
        from aiohttp import ClientError, ClientTimeout

        url = f"http://{self._settings.host}/json/state"
        try:
            async with self._session.post(
                url,
                json=payload,
                timeout=ClientTimeout(total=5),
                allow_redirects=False,
            ) as response:
                if response.status == 200:
                    return True
                logger.warning(
                    "Panel at %s refused live=%s: HTTP %s",
                    self._settings.host,
                    live,
                    response.status,
                )
        except (TimeoutError, OSError, ClientError) as err:
            logger.warning(
                "Panel at %s did not accept live=%s: %s", self._settings.host, live, err
            )
        return False

    async def _persist(self, rgb: bytes) -> None:
        """Write the frame over HTTP when live mode could not be set."""
        from aiohttp import ClientError, ClientTimeout

        url = f"http://{self._settings.host}/json/state"
        timeout = ClientTimeout(total=5)
        # One hex string per pixel. A 1024 square frame is about 200 ms of
        # pure Python, so the list is built off the server event loop.
        payloads = await asyncio.to_thread(persist_payloads, rgb, self._settings.segment)
        try:
            for payload in payloads:
                async with self._session.post(
                    url, json=payload, timeout=timeout, allow_redirects=False
                ) as response:
                    if response.status != 200:
                        logger.warning(
                            "Panel at %s refused the fallback frame: HTTP %s",
                            self._settings.host,
                            response.status,
                        )
                        return
        except (TimeoutError, OSError, ClientError) as err:
            logger.warning(
                "Panel at %s did not accept the fallback frame: %s",
                self._settings.host,
                err,
            )

    async def _send(self, rgb: bytes) -> None:
        """Send the DDP packets for one frame."""
        packets = build_ddp_packets(rgb, self._settings.width, self._settings.height)
        try:
            address = await self._resolve()
        except (TimeoutError, OSError, IndexError) as err:
            logger.warning(
                "DDP address for %s could not be resolved: %s",
                self._settings.host,
                err,
            )
            return
        loop = asyncio.get_running_loop()
        sock = self._open_socket()
        try:
            for index, packet in enumerate(packets):
                await asyncio.wait_for(loop.sock_sendto(sock, packet, address), 5)
                if index != len(packets) - 1:
                    await asyncio.sleep(0.001)
        except (TimeoutError, OSError) as err:
            self._address = None
            self._close_socket()
            logger.warning("DDP send to %s failed: %s", self._settings.host, err)

    def _open_socket(self) -> socket.socket:
        """Return the UDP socket, opening it on the first send."""
        if self._socket is None:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setblocking(False)
            self._socket = sock
        return self._socket

    def _close_socket(self) -> None:
        """Close the UDP socket, if one is open."""
        sock, self._socket = self._socket, None
        if sock is not None:
            sock.close()

    async def _resolve(self) -> tuple[str, int]:
        """Resolve the panel address once, and again after a send fails."""
        if self._address is not None:
            return self._address
        loop = asyncio.get_running_loop()
        infos = await asyncio.wait_for(
            loop.getaddrinfo(
                self._settings.host,
                self._settings.port,
                family=socket.AF_INET,
                type=socket.SOCK_DGRAM,
            ),
            5,
        )
        self._address = infos[0][4]
        return self._address

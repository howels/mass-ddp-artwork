"""DDP goes out even when the panel has no HTTP API."""

from __future__ import annotations

import asyncio
import socket
import threading
import time

import pytest

aiohttp = pytest.importorskip("aiohttp")

from provider.ddp import PanelDisplay, persist_payloads
from provider.settings import PanelSettings

_RGB = bytes((9, 8, 7))


def _settings(port: int) -> PanelSettings:
    return PanelSettings(
        host="127.0.0.1",
        port=port,
        width=1,
        height=1,
        segment=0,
        brightness=255,
        gamma=1.0,
        output_enabled=True,
        refresh_seconds=30,
        listen_port_first=8930,
        listen_port_last=8950,
    )


class _Response:
    def __init__(self, status: int, gate: asyncio.Event | None = None) -> None:
        self.status = status
        self._gate = gate

    async def __aenter__(self) -> _Response:
        if self._gate is not None:
            await self._gate.wait()
        return self

    async def __aexit__(self, *_exc: object) -> None:
        return None


class _Session:
    def __init__(self, gate: asyncio.Event | None = None, status: int = 200) -> None:
        self.posts: list[dict[str, object]] = []
        self._gate = gate
        self._status = status

    def post(self, _url: str, **kwargs: object) -> _Response:
        body = kwargs["json"]
        assert isinstance(body, dict)
        assert kwargs["allow_redirects"] is False
        self.posts.append(body)
        return _Response(self._status, self._gate)


async def test_a_clear_before_any_hold_does_not_post() -> None:
    """A matrix that never accepted live mode is not sent live:false."""
    session = _Session()
    display = PanelDisplay(session, _settings(9))
    await display.clear()
    assert session.posts == []
    await display.close()


async def test_packets_are_sent_before_the_hold_returns() -> None:
    """DDP is not delayed by a panel that never answers HTTP."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", 0))
    sock.setblocking(False)
    gate = asyncio.Event()
    session = _Session(gate)
    display = PanelDisplay(session, _settings(sock.getsockname()[1]))
    try:
        await display.show(_RGB)
        packet = await asyncio.wait_for(asyncio.get_running_loop().sock_recv(sock, 64), 2)
    finally:
        gate.set()
        await display.close()
        sock.close()
    assert packet[0] == 0x41
    assert packet[10:] == _RGB
    assert session.posts == [] or session.posts[0]["live"] is True


async def test_live_mode_is_released_only_after_it_was_accepted() -> None:
    """live:false follows a hold that returned HTTP 200, and only once."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", 0))
    sock.setblocking(False)
    session = _Session()
    display = PanelDisplay(session, _settings(sock.getsockname()[1]))
    try:
        await display.show(_RGB)
        await asyncio.wait_for(asyncio.get_running_loop().sock_recv(sock, 64), 2)
        for _ in range(50):
            if session.posts:
                break
            await asyncio.sleep(0.02)
        await display.clear()
        await display.clear()
    finally:
        await display.close()
        sock.close()
    assert session.posts == [{"live": True, "on": True, "bri": 255}, {"live": False}]


async def _wait_until_hold_finished(display: PanelDisplay) -> None:
    """Wait until the live-mode task has returned."""
    for _ in range(50):
        task = display._hold_task
        if task is not None and task.done():
            assert task.exception() is None
            return
        await asyncio.sleep(0.02)
    raise AssertionError("the hold task did not finish")


async def test_a_refused_hold_posts_the_first_fallback_chunk_from_a_worker(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A refused live mode posts the first segment chunk, built off the event loop.

    257 pixels is one past a 256-pixel chunk. The second chunk is built with the
    first, and the HTTP 404 on the first chunk stops the post loop before it.
    Another show inside the minute does not build again. Once the attempt is 60
    seconds old, the same two posts happen again.
    """
    pixels = 257
    rgb = bytes(channel for index in range(pixels) for channel in (index % 256, 0, 0))
    built: list[list[dict[str, object]]] = []
    loop_thread = threading.current_thread()

    def build(frame: bytes, segment: int) -> list[dict[str, object]]:
        assert threading.current_thread() is not loop_thread
        payloads = persist_payloads(frame, segment)
        built.append(payloads)
        return payloads

    monkeypatch.setattr("provider.ddp.persist_payloads", build)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", 0))
    sock.setblocking(False)
    session = _Session(status=404)
    settings = _settings(sock.getsockname()[1])
    display = PanelDisplay(
        session,
        PanelSettings(
            host=settings.host,
            port=settings.port,
            width=pixels,
            height=1,
            segment=2,
            brightness=settings.brightness,
            gamma=settings.gamma,
            output_enabled=True,
            refresh_seconds=settings.refresh_seconds,
            listen_port_first=settings.listen_port_first,
            listen_port_last=settings.listen_port_last,
        ),
    )
    try:
        await display.show(rgb)
        await asyncio.wait_for(asyncio.get_running_loop().sock_recv(sock, 2048), 2)
        await _wait_until_hold_finished(display)
        await display.show(rgb)
        await asyncio.sleep(0.05)
        assert len(built) == 1
        assert len(session.posts) == 2
        display._hold_attempted = time.monotonic() - 60
        await display.show(rgb)
        await _wait_until_hold_finished(display)
    finally:
        await display.close()
        sock.close()
    expected = persist_payloads(rgb, 2)
    assert built == [expected, expected]
    assert len(expected) == 2
    live = {"live": True, "on": True, "bri": 255}
    assert session.posts == [live, expected[0], live, expected[0]]

"""Sendspin artwork client for one panel, and the task that keeps it connected."""

from __future__ import annotations

import asyncio
import os
from collections.abc import Callable, Coroutine
from contextlib import suppress
from pathlib import Path
from typing import TYPE_CHECKING, Any

from aiosendspin.client import SendspinClient
from aiosendspin.models.artwork import ArtworkChannel, ArtworkStatePayload
from aiosendspin.models.core import DeviceInfo
from aiosendspin.models.types import ArtworkSource, PictureFormat, Roles
from aiosendspin.noise.keys import Identity, b64url_decode
from aiosendspin.noise.trust_store import FileClientPairingStore

from .frame import render_frame

if TYPE_CHECKING:
    import logging

    from .ddp import PanelDisplay
    from .settings import PanelSettings


class ArtworkSession:
    """
    One artwork client and the DDP output it drives.

    The client asks Sendspin for a square album image. The session stretches
    that image to the panel. Playback reaches the panel only while this client
    is grouped with the speaker, which is the Sendspin group membership and is
    not decided here.
    """

    def __init__(
        self,
        logger: logging.Logger,
        display: PanelDisplay,
        settings: PanelSettings,
        state_dir: Path,
        client_name: str,
    ) -> None:
        """
        Prepare the session. ``start`` opens the connection.

        :param logger: Provider logger.
        :param display: The panel this session sends to.
        :param settings: Current panel settings.
        :param state_dir: Directory for the client identity and pairing store.
        :param client_name: Name Music Assistant shows for the display player.
        """
        self._logger = logger
        self._display = display
        self._settings = settings
        self._state_dir = state_dir
        self._client_name = client_name
        self._stopped = False
        self._run_task: asyncio.Task[None] | None = None
        self._refresh_task: asyncio.Task[None] | None = None
        self._client: SendspinClient | None = None
        self._disconnected = asyncio.Event()
        self._generation = 0
        self._jpeg: bytes | None = None
        self._frame: bytes | None = None
        self._render_lock = asyncio.Lock()
        self._refresh_wait = asyncio.Event()
        self._create_task: Callable[..., asyncio.Task[Any]] | None = None
        self._frame_task: asyncio.Task[None] | None = None
        self._clear_task: asyncio.Task[None] | None = None
        self._task_prefix = "ddp-artwork"

    def update_settings(self, settings: PanelSettings) -> None:
        """
        Apply playback settings without reconnecting.

        A change of host, size, or server URL reloads the provider instead.

        :param settings: The new settings.
        """
        previous = self._settings
        self._settings = settings
        self._display.update_settings(settings)
        if settings.refresh_seconds != previous.refresh_seconds:
            self._refresh_wait.set()
        if not settings.output_enabled:
            if previous.output_enabled:
                self._spawn(self._display.release_if_disabled(), "clear")
            return
        if self._jpeg is not None and (
            not previous.output_enabled
            or settings.brightness != previous.brightness
            or settings.gamma != previous.gamma
        ):
            self._spawn(self._apply_artwork(self._jpeg), "frame", abort_existing=True)

    async def start(self, create_task: Callable[..., asyncio.Task[Any]], task_prefix: str) -> None:
        """
        Connect to Sendspin and start refreshing the panel.

        :param create_task: The server's task factory, so the tasks are cancelled on shutdown.
        :param task_prefix: Prefix for task ids. One running task id is shared by every
            instance, so the prefix is the provider instance id.
        """
        self._create_task = create_task
        self._task_prefix = task_prefix
        self._run_task = create_task(self._run(), task_id=f"{task_prefix}-connect")
        self._refresh_task = create_task(self._refresh(), task_id=f"{task_prefix}-refresh")

    async def stop(self) -> None:
        """Disconnect, stop refreshing, and release the panel."""
        self._stopped = True
        self._refresh_wait.set()
        self._disconnected.set()
        tasks = (self._refresh_task, self._run_task, self._frame_task, self._clear_task)
        for task in tasks:
            if task is not None:
                task.cancel()
        for task in tasks:
            if task is None:
                continue
            with suppress(asyncio.CancelledError):
                await task
        await self._close_client()
        await self._display.close()

    def _spawn(
        self,
        work: Coroutine[Any, Any, None],
        task_id: str,
        *,
        abort_existing: bool = False,
    ) -> None:
        """Run one coroutine on the server's task factory."""
        full_id = f"{self._task_prefix}-{task_id}"
        if self._create_task is None:
            task = asyncio.get_running_loop().create_task(work, name=full_id)
        else:
            task = self._create_task(
                work, task_id=full_id, abort_existing=abort_existing
            )
        if task_id == "frame":
            self._frame_task = task
        elif task_id == "clear":
            self._clear_task = task

    def _on_artwork(self, channel: int, payload: bytes) -> None:
        """Queue one artwork delivery. Channel 0 is the album image."""
        if channel != 0 or self._stopped:
            return
        self._spawn(self._apply_artwork(payload), "frame", abort_existing=True)

    def _frame_is_current(self, frame: bytes) -> bool:
        """Return whether this buffer is still the frame the panel should show."""
        return (
            not self._stopped and self._settings.output_enabled and self._frame is frame
        )

    async def _apply_artwork(self, payload: bytes) -> None:
        """Render the latest image and send it, or clear the panel for an empty image."""
        async with self._render_lock:
            if self._stopped:
                return
            self._generation += 1
            generation = self._generation
            if not payload:
                self._jpeg = None
                self._frame = None
                await self._display.clear()
                return
            settings = self._settings
            try:
                frame = await asyncio.to_thread(
                    render_frame,
                    payload,
                    settings.width,
                    settings.height,
                    settings.brightness,
                    settings.gamma,
                )
            except ValueError as err:
                self._logger.warning("Ignoring artwork: %s", err)
                return
            if generation != self._generation or self._stopped:
                return
            self._jpeg = payload
            self._frame = frame
            if self._settings.output_enabled:
                await self._display.show(frame, lambda frame=frame: self._frame_is_current(frame))

    async def _refresh(self) -> None:
        """Send the current frame again so the panel keeps it."""
        while not self._stopped:
            self._refresh_wait.clear()
            try:
                await asyncio.wait_for(
                    self._refresh_wait.wait(), self._settings.refresh_seconds
                )
            except TimeoutError:
                pass
            if self._stopped:
                return
            frame = self._frame
            if frame is not None and self._settings.output_enabled:
                await self._display.show(frame, lambda frame=frame: self._frame_is_current(frame))

    async def _run(self) -> None:
        """Connect, and connect again after the server drops the session."""
        delay = 1.0
        try:
            while not self._stopped:
                try:
                    await self._connect_once()
                    delay = 1.0
                    await self._disconnected.wait()
                except asyncio.CancelledError:
                    raise
                except Exception:
                    self._logger.exception("Artwork client failed to connect")
                finally:
                    await self._close_client()
                if self._stopped:
                    break
                self._logger.info("Reconnecting the artwork client in %.0f seconds", delay)
                await asyncio.sleep(delay)
                delay = min(delay * 2, 30.0)
        except asyncio.CancelledError:
            pass

    async def _connect_once(self) -> None:
        """Open one admitted connection and declare the album channel."""
        identity = _load_identity(self._state_dir / "identity.key")
        store = await FileClientPairingStore.open(self._state_dir / "pairing.json")
        side = self._settings.request_side
        client = SendspinClient(
            identity,
            self._client_name,
            [Roles.ARTWORK],
            pairing_store=store,
            device_info=DeviceInfo(manufacturer="Music Assistant", product_name="DDP Artwork"),
            artwork_state=ArtworkStatePayload(
                channels=[
                    ArtworkChannel(
                        source=ArtworkSource.ALBUM,
                        format=PictureFormat.JPEG,
                        width=side,
                        height=side,
                    )
                ]
            ),
        )
        await client.set_unpaired_access(enabled=True)
        self._disconnected.clear()
        client.add_artwork_listener(self._on_artwork)
        client.add_disconnect_listener(self._disconnected.set)
        self._client = client
        await client.connect(self._settings.server_url)
        self._logger.info(
            "Artwork client %s connected to %s",
            identity.peer_id,
            self._settings.server_url,
        )

    async def _close_client(self) -> None:
        """Drop the current client, if one is open."""
        client, self._client = self._client, None
        if client is None:
            return
        with suppress(Exception):
            await client.disconnect()


def _load_identity(path: Path) -> Identity:
    """Return the persisted client identity, creating it on first use."""
    if path.is_file():
        return Identity.from_private_bytes(b64url_decode(path.read_text(encoding="ascii").strip()))
    identity = Identity.generate()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, identity.private_b64u.encode("ascii"))
    finally:
        os.close(fd)
    return identity

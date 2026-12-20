"""A free loopback port for each artwork client."""

from __future__ import annotations

import asyncio
import socket


class ListenPortsExhausted(Exception):
    """Every port in the configured range is already taken."""

    def __init__(self, first: int, last: int) -> None:
        """
        Record the range that could not provide a port.

        :param first: First port of the range, inclusive.
        :param last: Last port of the range, inclusive.
        """
        super().__init__(f"No free port between {first} and {last}.")
        self.first = first
        self.last = last


class ListenPorts:
    """Hand out the lowest free port in a range, one per owner."""

    def __init__(self) -> None:
        """Start with nothing reserved."""
        self._lock = asyncio.Lock()
        self._held: dict[str, int] = {}

    async def claim(
        self,
        owner: str,
        first: int,
        last: int,
        skip: set[int] | None = None,
    ) -> int:
        """
        Reserve the lowest port in the range that accepts a loopback bind.

        A port reserved by another owner is skipped, as is any port in ``skip``
        or any port another process is already listening on.

        :param owner: Instance that will listen on the port.
        :param first: First port of the range, inclusive.
        :param last: Last port of the range, inclusive.
        :param skip: Ports this owner already failed to listen on.
        :raises ListenPortsExhausted: Nothing in the range is free.
        """
        skipped = skip or set()
        async with self._lock:
            used = {port for who, port in self._held.items() if who != owner}
            for port in range(first, last + 1):
                if port in used or port in skipped or not _loopback_port_free(port):
                    continue
                self._held[owner] = port
                return port
        raise ListenPortsExhausted(first, last)

    async def release(self, owner: str) -> None:
        """Drop the port reserved for ``owner``, if one is reserved."""
        async with self._lock:
            self._held.pop(owner, None)


def _loopback_port_free(port: int) -> bool:
    """Return whether ``127.0.0.1`` accepts a TCP bind on ``port``."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind(("127.0.0.1", port))
    except OSError:
        return False
    else:
        return True
    finally:
        sock.close()


PORTS = ListenPorts()

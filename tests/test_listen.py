"""Each artwork instance takes the lowest free loopback port in its range."""

from __future__ import annotations

import asyncio
import socket

import pytest

from provider.listen import ListenPorts, ListenPortsExhausted


def test_each_owner_gets_the_lowest_free_port() -> None:
    """The second owner skips the port the first one holds, and a release frees it."""

    async def check() -> None:
        ports = ListenPorts()
        first = await ports.claim("one", 20000, 20020)
        second = await ports.claim("two", 20000, 20020)
        assert first < second
        await ports.release("one")
        third = await ports.claim("three", 20000, 20020)
        assert third == first
        await ports.release("two")
        await ports.release("three")

    asyncio.run(check())


def test_a_port_another_process_holds_is_skipped() -> None:
    """A bind probe treats a port that is already listening as taken."""
    held = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    held.bind(("127.0.0.1", 0))
    busy = held.getsockname()[1]
    try:

        async def check() -> None:
            ports = ListenPorts()
            chosen = await ports.claim("panel", busy, busy + 5)
            assert chosen != busy
            await ports.release("panel")

        asyncio.run(check())
    finally:
        held.close()


def test_an_exhausted_range_raises() -> None:
    """Setup fails when every port in the range is taken."""
    held = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    held.bind(("127.0.0.1", 0))
    busy = held.getsockname()[1]
    try:

        async def check() -> None:
            with pytest.raises(ListenPortsExhausted):
                await ListenPorts().claim("panel", busy, busy)

        asyncio.run(check())
    finally:
        held.close()


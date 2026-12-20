"""Constants for the DDP artwork provider."""

from __future__ import annotations

from typing import Final

CONF_HOST: Final[str] = "host"
CONF_PORT: Final[str] = "port"
CONF_WIDTH: Final[str] = "width"
CONF_HEIGHT: Final[str] = "height"
CONF_SEGMENT: Final[str] = "segment"
CONF_OUTPUT_ENABLED: Final[str] = "output_enabled"
CONF_BRIGHTNESS: Final[str] = "brightness"
CONF_GAMMA: Final[str] = "gamma"
CONF_REFRESH_SECONDS: Final[str] = "refresh_seconds"
CONF_LISTEN_PORT_FIRST: Final[str] = "listen_port_first"
CONF_LISTEN_PORT_LAST: Final[str] = "listen_port_last"

DEFAULT_PORT: Final[int] = 4048
DEFAULT_WIDTH: Final[int] = 64
DEFAULT_HEIGHT: Final[int] = 64
DEFAULT_SEGMENT: Final[int] = 0
DEFAULT_OUTPUT_ENABLED: Final[bool] = True
DEFAULT_BRIGHTNESS: Final[int] = 255
# ha_ddp2wled applies exponent 1/gamma. Its service default is 0.5, and the
# album-art automations leave gamma unset, so the panels already use this curve.
DEFAULT_GAMMA: Final[float] = 0.5
DEFAULT_REFRESH_SECONDS: Final[int] = 2
# The Sendspin server listens on 8927. A Sendspin client listener defaults to
# 8928. This range sits above both, so a panel does not take either port.
DEFAULT_LISTEN_PORT_FIRST: Final[int] = 8930
DEFAULT_LISTEN_PORT_LAST: Final[int] = 8950
# WLED drops a realtime frame about 2.5 seconds after the last packet.
WLED_REALTIME_TIMEOUT_SECONDS: Final[float] = 2.5

# Sendspin serves an artwork channel at up to this size on a side.
MAX_ARTWORK_SIDE: Final[int] = 512
MAX_ARTWORK_PIXELS: Final[int] = MAX_ARTWORK_SIDE * MAX_ARTWORK_SIDE
# A 512 square JPEG is far smaller than this. Anything larger is refused before decode.
MAX_ARTWORK_BYTES: Final[int] = 1024 * 1024
MAX_PANEL_SIDE: Final[int] = 1024

DDP_MAX_PIXELS_PER_PACKET: Final[int] = 480
# WLED parses each JSON state body into a fixed document, so a whole frame
# is written as several short requests.
PERSIST_CHUNK_PIXELS: Final[int] = 256
# Repeat the live-mode HTTP request after this long without one.
PREPARE_INTERVAL_SECONDS: Final[float] = 60.0

_IMMEDIATE_KEYS: Final[frozenset[str]] = frozenset(
    {CONF_OUTPUT_ENABLED, CONF_BRIGHTNESS, CONF_GAMMA, CONF_REFRESH_SECONDS}
)
IMMEDIATE_APPLY_KEYS: Final[frozenset[str]] = frozenset(
    f"values/{key}" for key in _IMMEDIATE_KEYS
)

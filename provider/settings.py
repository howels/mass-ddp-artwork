"""Panel settings for one DDP artwork instance."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from .constants import (
    CONF_BRIGHTNESS,
    CONF_GAMMA,
    CONF_HEIGHT,
    CONF_HOST,
    CONF_OUTPUT_ENABLED,
    CONF_PORT,
    CONF_LISTEN_PORT_FIRST,
    CONF_LISTEN_PORT_LAST,
    CONF_REFRESH_SECONDS,
    CONF_SEGMENT,
    CONF_WIDTH,
    DEFAULT_BRIGHTNESS,
    DEFAULT_GAMMA,
    DEFAULT_HEIGHT,
    DEFAULT_LISTEN_PORT_FIRST,
    DEFAULT_LISTEN_PORT_LAST,
    DEFAULT_OUTPUT_ENABLED,
    DEFAULT_PORT,
    DEFAULT_REFRESH_SECONDS,
    DEFAULT_SEGMENT,
    DEFAULT_WIDTH,
    MAX_ARTWORK_SIDE,
    MAX_PANEL_SIDE,
)

if TYPE_CHECKING:
    from collections.abc import Mapping


class SettingsError(ValueError):
    """The stored panel settings cannot be used."""

    def __init__(self, message: str, translation_key: str) -> None:
        """
        Record the failure.

        :param message: English description.
        :param translation_key: Key under the provider's errors catalog.
        """
        super().__init__(message)
        self.translation_key = translation_key


@dataclass(frozen=True, slots=True)
class PanelSettings:
    """The settings that decide what is sent to one panel."""

    host: str
    port: int
    width: int
    height: int
    segment: int
    brightness: int
    gamma: float
    output_enabled: bool
    refresh_seconds: float
    listen_port_first: int
    listen_port_last: int

    @property
    def request_side(self) -> int:
        """Square side to ask Sendspin for, capped at the size the server will serve."""
        return min(MAX_ARTWORK_SIDE, max(self.width, self.height))

    @property
    def endpoint(self) -> tuple[str, int, int]:
        """Host, port, and segment. The triple must be unique among instances."""
        return (self.host.casefold(), self.port, self.segment)


def settings_from_mapping(values: Mapping[str, object]) -> PanelSettings:
    """
    Build panel settings from stored config and setup values.

    :param values: Keys from the provider config. Missing keys take the defaults.
    :raises SettingsError: The host is empty, or a dimension is outside 1..1024.
    """
    host = str(values.get(CONF_HOST) or "").strip()
    if not host:
        raise SettingsError("A panel host is required.", "host_required")
    if any(character in host for character in "/@\\?#: \t\r\n"):
        raise SettingsError(
            "The panel host must be a hostname or an address, without a port or a path.",
            "host_invalid",
        )
    port = _bounded_int(values.get(CONF_PORT, DEFAULT_PORT), DEFAULT_PORT, "port")
    if not 1 <= port <= 65535:
        raise SettingsError("The DDP port must be between 1 and 65535.", "port_invalid")
    width = _bounded_int(values.get(CONF_WIDTH, DEFAULT_WIDTH), DEFAULT_WIDTH, "width")
    height = _bounded_int(values.get(CONF_HEIGHT, DEFAULT_HEIGHT), DEFAULT_HEIGHT, "height")
    if not 1 <= width <= MAX_PANEL_SIDE or not 1 <= height <= MAX_PANEL_SIDE:
        raise SettingsError(
            "Width and height must be between 1 and 1024.",
            "dimensions_invalid",
        )
    brightness = _bounded_int(
        values.get(CONF_BRIGHTNESS, DEFAULT_BRIGHTNESS), DEFAULT_BRIGHTNESS, "brightness"
    )
    brightness = min(255, max(0, brightness))
    gamma = _float(values.get(CONF_GAMMA, DEFAULT_GAMMA), DEFAULT_GAMMA)
    if gamma <= 0:
        gamma = DEFAULT_GAMMA
    refresh = _float(
        values.get(CONF_REFRESH_SECONDS, DEFAULT_REFRESH_SECONDS),
        DEFAULT_REFRESH_SECONDS,
    )
    refresh = min(60.0, max(1.0, refresh))
    segment = _bounded_int(values.get(CONF_SEGMENT, DEFAULT_SEGMENT), DEFAULT_SEGMENT, "segment")
    segment = min(255, max(0, segment))
    listen_first = _bounded_int(
        values.get(CONF_LISTEN_PORT_FIRST, DEFAULT_LISTEN_PORT_FIRST),
        DEFAULT_LISTEN_PORT_FIRST,
        "listen_port_first",
    )
    listen_last = _bounded_int(
        values.get(CONF_LISTEN_PORT_LAST, DEFAULT_LISTEN_PORT_LAST),
        DEFAULT_LISTEN_PORT_LAST,
        "listen_port_last",
    )
    if not 1 <= listen_first <= 65535 or not 1 <= listen_last <= 65535 or listen_first > listen_last:
        raise SettingsError(
            "The listen port range must run from a lower port to a higher one, "
            "between 1 and 65535.",
            "listen_range_invalid",
        )
    output = values.get(CONF_OUTPUT_ENABLED, DEFAULT_OUTPUT_ENABLED)
    return PanelSettings(
        host=host,
        port=port,
        width=width,
        height=height,
        segment=segment,
        brightness=brightness,
        gamma=gamma,
        output_enabled=output is not False and output != "false",
        refresh_seconds=refresh,
        listen_port_first=listen_first,
        listen_port_last=listen_last,
    )


def _bounded_int(value: object, default: int, label: str) -> int:
    """Return value as an int, or the default when it is not one."""
    if isinstance(value, bool) or value is None:
        return default
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        try:
            return int(value)
        except ValueError:
            return default
    raise SettingsError(f"{label} is not an integer.", "dimensions_invalid")


def _float(value: object, default: float) -> float:
    """Return value as a float, or the default when it is not one."""
    if isinstance(value, bool) or value is None:
        return default
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return default
    return default

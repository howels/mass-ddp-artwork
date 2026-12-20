"""DDP artwork provider: one Sendspin display player per matrix."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from music_assistant_models.config_entries import ConfigEntry
from music_assistant_models.enums import ConfigEntryType
from music_assistant_models.errors import SetupFailedError

from music_assistant.models.plugin import PluginProvider

from .constants import (
    CONF_BRIGHTNESS,
    CONF_GAMMA,
    CONF_HEIGHT,
    CONF_HOST,
    CONF_LISTEN_PORT_FIRST,
    CONF_LISTEN_PORT_LAST,
    CONF_OUTPUT_ENABLED,
    CONF_PORT,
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
    IMMEDIATE_APPLY_KEYS,
)
from .ddp import PanelDisplay
from .listen import ListenPortsExhausted
from .session import ArtworkSession
from .settings import PanelSettings, SettingsError, settings_from_mapping

if TYPE_CHECKING:
    from music_assistant_models.config_entries import ProviderConfig


class DdpArtworkProvider(PluginProvider):
    """Provider that shows a Sendspin group's album art on one DDP matrix."""

    _session: ArtworkSession | None = None

    async def get_config_entries(self) -> tuple[ConfigEntry, ...]:
        """Return the options for this panel."""
        return (
            ConfigEntry(
                key=CONF_HOST,
                type=ConfigEntryType.STRING,
                default_value="",
                category="panel",
            ),
            ConfigEntry(
                key=CONF_PORT,
                type=ConfigEntryType.INTEGER,
                default_value=DEFAULT_PORT,
                category="panel",
            ),
            ConfigEntry(
                key=CONF_WIDTH,
                type=ConfigEntryType.INTEGER,
                default_value=DEFAULT_WIDTH,
                category="panel",
            ),
            ConfigEntry(
                key=CONF_HEIGHT,
                type=ConfigEntryType.INTEGER,
                default_value=DEFAULT_HEIGHT,
                category="panel",
            ),
            ConfigEntry(
                key=CONF_SEGMENT,
                type=ConfigEntryType.INTEGER,
                default_value=DEFAULT_SEGMENT,
                range=(0, 255),
                category="panel",
            ),
            ConfigEntry(
                key=CONF_OUTPUT_ENABLED,
                type=ConfigEntryType.BOOLEAN,
                default_value=DEFAULT_OUTPUT_ENABLED,
                immediate_apply=True,
                category="playback",
            ),
            ConfigEntry(
                key=CONF_BRIGHTNESS,
                type=ConfigEntryType.INTEGER,
                default_value=DEFAULT_BRIGHTNESS,
                range=(0, 255),
                immediate_apply=True,
                category="playback",
            ),
            ConfigEntry(
                key=CONF_GAMMA,
                type=ConfigEntryType.FLOAT,
                default_value=DEFAULT_GAMMA,
                range=(0, 3),
                step=0.1,
                immediate_apply=True,
                category="playback",
            ),
            ConfigEntry(
                key=CONF_REFRESH_SECONDS,
                type=ConfigEntryType.INTEGER,
                default_value=DEFAULT_REFRESH_SECONDS,
                range=(1, 60),
                immediate_apply=True,
                category="playback",
            ),
            ConfigEntry(
                key=CONF_LISTEN_PORT_FIRST,
                type=ConfigEntryType.INTEGER,
                default_value=DEFAULT_LISTEN_PORT_FIRST,
                advanced=True,
                category="advanced",
            ),
            ConfigEntry(
                key=CONF_LISTEN_PORT_LAST,
                type=ConfigEntryType.INTEGER,
                default_value=DEFAULT_LISTEN_PORT_LAST,
                advanced=True,
                category="advanced",
            ),
        )

    async def handle_async_init(self) -> None:
        """Reject a panel another instance already drives, then connect."""
        settings = self._settings_or_fail()
        await self._reject_duplicate(settings)
        sendspin = self.mass.get_provider("sendspin")
        server = getattr(sendspin, "server_api", None) if sendspin is not None else None
        if server is None:
            raise SetupFailedError(
                "The Sendspin server is not running.",
                translation_key="sendspin_unavailable",
                translation_owner=self.translation_owner,
            )
        display = PanelDisplay(self.mass.http_session, settings)
        session = ArtworkSession(
            self.logger,
            display,
            settings,
            Path(self.mass.cache_path) / "ddp_artwork" / self.instance_id,
            self.name,
        )
        try:
            await session.start(
                self.mass.create_task,
                self.instance_id,
                lambda url: server.connect_to_client(url, retry_initial_connection=True),
                server.disconnect_from_client,
            )
        except ListenPortsExhausted as err:
            raise SetupFailedError(
                str(err),
                translation_key="listen_range_exhausted",
                translation_owner=self.translation_owner,
            ) from err
        self._session = session
        self.logger.info(
            "DDP artwork panel %s sends %dx%d frames to %s:%s",
            self.name,
            settings.width,
            settings.height,
            settings.host,
            settings.port,
        )

    async def unload(self, is_removed: bool = False) -> None:
        """Disconnect the artwork client and release the panel."""
        if self._session is not None:
            await self._session.stop()
            self._session = None

    async def update_config(self, config: ProviderConfig, changed_keys: set[str]) -> None:
        """Apply playback settings in place. A panel or listen-range change reloads the instance."""
        if (
            self._session is not None
            and changed_keys
            and "name" not in changed_keys
            and changed_keys <= IMMEDIATE_APPLY_KEYS
        ):
            self.config = config
            self._session.update_settings(self._settings_or_fail())
            return
        if changed_keys == {"name"}:
            # The Sendspin hello carries the instance name, and a name-only change
            # does not reload the provider on its own.
            self.config = config
            self.mass.call_later(
                1,
                self.mass.load_provider_config,
                config,
                task_id=f"load_provider_{self.instance_id}",
            )
            return
        await super().update_config(config, changed_keys)

    def _settings_or_fail(self) -> PanelSettings:
        """Return the current settings, or fail setup when they cannot be used."""
        try:
            return settings_from_mapping(self._stored_values())
        except SettingsError as err:
            raise SetupFailedError(
                str(err),
                translation_key=err.translation_key,
                translation_owner=self.translation_owner,
            ) from err

    def _stored_values(self) -> dict[str, object]:
        """Return setup values overlaid with the options the user has saved."""
        keys = (
            CONF_HOST,
            CONF_PORT,
            CONF_WIDTH,
            CONF_HEIGHT,
            CONF_SEGMENT,
            CONF_OUTPUT_ENABLED,
            CONF_BRIGHTNESS,
            CONF_GAMMA,
            CONF_REFRESH_SECONDS,
            CONF_LISTEN_PORT_FIRST,
            CONF_LISTEN_PORT_LAST,
        )
        values: dict[str, object] = {}
        for key in keys:
            setup_value = self.get_setup_value(key)
            option = self.mass.config.get_raw_provider_config_value(self.instance_id, key)
            if option is not None:
                values[key] = option
            elif setup_value is not None:
                values[key] = setup_value
        return values

    async def _reject_duplicate(self, settings: PanelSettings) -> None:
        """Fail when another instance already sends to this host and segment."""
        for sibling in await self.mass.config.get_provider_configs(provider_domain=self.domain):
            if sibling.instance_id == self.instance_id:
                continue
            if _sibling_endpoint(self, sibling.instance_id) == settings.endpoint:
                raise SetupFailedError(
                    f"{settings.host}:{settings.port} segment {settings.segment} "
                    "is already used by another DDP artwork panel",
                    translation_key="endpoint_in_use",
                    translation_owner=self.translation_owner,
                )


def _sibling_endpoint(
    provider: DdpArtworkProvider, instance_id: str
) -> tuple[str, int, int] | None:
    """Return another instance's host, port, and segment, or None when it has no host yet."""
    config = provider.mass.config
    host = config.get_raw_provider_config_value(instance_id, CONF_HOST)
    if not host:
        host = config.get_provider_setup_value(instance_id, CONF_HOST)
    if not isinstance(host, str) or not host.strip():
        return None
    port = _sibling_int(provider, instance_id, CONF_PORT, DEFAULT_PORT)
    segment = _sibling_int(provider, instance_id, CONF_SEGMENT, DEFAULT_SEGMENT)
    return (host.strip().casefold(), port, segment)


def _sibling_int(
    provider: DdpArtworkProvider, instance_id: str, key: str, default: int
) -> int:
    """Return an integer option from another instance, or the default."""
    config = provider.mass.config
    value = config.get_raw_provider_config_value(instance_id, key)
    if value is None:
        value = config.get_provider_setup_value(instance_id, key, default)
    if isinstance(value, bool) or not isinstance(value, int):
        return default
    return value

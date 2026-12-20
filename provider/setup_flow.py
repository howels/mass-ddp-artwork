"""Setup flow for one DDP artwork panel."""

from __future__ import annotations

from typing import TYPE_CHECKING

from music_assistant_models.config_entries import ConfigEntry
from music_assistant_models.enums import ConfigEntryType

from music_assistant.models.setup_flow import SetupFlowError

from .constants import (
    CONF_HEIGHT,
    CONF_HOST,
    CONF_PORT,
    CONF_SEGMENT,
    CONF_WIDTH,
    DEFAULT_HEIGHT,
    DEFAULT_PORT,
    DEFAULT_SEGMENT,
    DEFAULT_WIDTH,
)
from .settings import SettingsError, settings_from_mapping

if TYPE_CHECKING:
    from music_assistant.models.setup_flow import SetupSession


async def run_setup(session: SetupSession) -> None:
    """
    Ask for the panel this instance drives.

    :param session: The setup session.
    """
    prefill = dict(session.context.setup_data)
    prefill.update(session.context.values)
    errors: dict[str, str | SetupFlowError] | None = None
    while True:
        values = await session.form(
            [
                ConfigEntry(
                    key=CONF_HOST,
                    type=ConfigEntryType.STRING,
                    default_value="",
                    value=prefill.get(CONF_HOST) or "",
                ),
                ConfigEntry(
                    key=CONF_PORT,
                    type=ConfigEntryType.INTEGER,
                    default_value=DEFAULT_PORT,
                    value=prefill.get(CONF_PORT, DEFAULT_PORT),
                ),
                ConfigEntry(
                    key=CONF_WIDTH,
                    type=ConfigEntryType.INTEGER,
                    default_value=DEFAULT_WIDTH,
                    value=prefill.get(CONF_WIDTH, DEFAULT_WIDTH),
                ),
                ConfigEntry(
                    key=CONF_HEIGHT,
                    type=ConfigEntryType.INTEGER,
                    default_value=DEFAULT_HEIGHT,
                    value=prefill.get(CONF_HEIGHT, DEFAULT_HEIGHT),
                ),
                ConfigEntry(
                    key=CONF_SEGMENT,
                    type=ConfigEntryType.INTEGER,
                    default_value=DEFAULT_SEGMENT,
                    value=prefill.get(CONF_SEGMENT, DEFAULT_SEGMENT),
                    range=(0, 255),
                ),
            ],
            step_id="user",
            errors=errors,
            last_step=True,
        )
        prefill = dict(values)
        try:
            settings = settings_from_mapping(values)
        except SettingsError as err:
            errors = {
                "base": SetupFlowError(
                    str(err),
                    translation_key=err.translation_key,
                    translation_owner=f"provider.{session.context.domain}",
                )
            }
            continue
        if await _endpoint_taken(session, settings.host, settings.port, settings.segment):
            errors = {
                "base": SetupFlowError(
                    f"{settings.host}:{settings.port} segment {settings.segment} "
                    "is already used by another DDP artwork panel",
                    translation_key="endpoint_in_use",
                    translation_owner=f"provider.{session.context.domain}",
                )
            }
            continue
        panel = {
            CONF_HOST: settings.host,
            CONF_PORT: settings.port,
            CONF_WIDTH: settings.width,
            CONF_HEIGHT: settings.height,
            CONF_SEGMENT: settings.segment,
        }
        try:
            await session.finish(panel, options=panel)
        except SetupFlowError as err:
            errors = {"base": err}
            continue
        return


async def _endpoint_taken(session: SetupSession, host: str, port: int, segment: int) -> bool:
    """Return whether another instance already sends to this host, port, and segment."""
    own_id = session.context.instance_id
    endpoint = (host.casefold(), port, segment)
    configs = session.mass.config.get_provider_configs
    for sibling in await configs(provider_domain=session.context.domain):
        if sibling.instance_id == own_id:
            continue
        sibling_host = session.mass.config.get_raw_provider_config_value(
            sibling.instance_id, CONF_HOST
        )
        if not sibling_host:
            sibling_host = session.mass.config.get_provider_setup_value(
                sibling.instance_id, CONF_HOST
            )
        if not isinstance(sibling_host, str) or not sibling_host.strip():
            continue
        sibling_port = _stored_int(session, sibling.instance_id, CONF_PORT, DEFAULT_PORT)
        sibling_segment = _stored_int(session, sibling.instance_id, CONF_SEGMENT, DEFAULT_SEGMENT)
        if (sibling_host.strip().casefold(), sibling_port, sibling_segment) == endpoint:
            return True
    return False


def _stored_int(session: SetupSession, instance_id: str, key: str, default: int) -> int:
    """Return an integer option from an instance, or the default."""
    value = session.mass.config.get_raw_provider_config_value(instance_id, key)
    if value is None:
        value = session.mass.config.get_provider_setup_value(instance_id, key, default)
    if isinstance(value, bool) or not isinstance(value, int):
        return default
    return value

"""DDP artwork plugin for Music Assistant.

Each instance is a Sendspin artwork client and appears as a display player.
Grouping that player with a speaker makes the panel show that group's cover.
The client asks for a square image, stretches it to the panel, and sends the
pixels to a DDP matrix.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from music_assistant_models.config_entries import ProviderConfig
    from music_assistant_models.enums import ProviderFeature
    from music_assistant_models.provider import ProviderManifest

    from music_assistant.mass import MusicAssistant
    from music_assistant.models import ProviderInstanceType

SUPPORTED_FEATURES: set[ProviderFeature] = set()


async def setup(
    mass: MusicAssistant,
    manifest: ProviderManifest,
    config: ProviderConfig,
) -> ProviderInstanceType:
    """Initialize the provider instance."""
    from .provider import DdpArtworkProvider  # noqa: PLC0415

    return DdpArtworkProvider(mass, manifest, config, SUPPORTED_FEATURES)

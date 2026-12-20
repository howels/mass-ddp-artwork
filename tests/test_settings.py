"""Panel settings decide the square Sendspin is asked for and the DDP target."""

from __future__ import annotations

import pytest

from provider.constants import MAX_ARTWORK_SIDE
from provider.settings import SettingsError, settings_from_mapping


def test_a_wide_panel_asks_for_a_square_of_its_longer_side() -> None:
    """The server letterboxes. Stretching a square locally keeps the current look."""
    settings = settings_from_mapping({"host": "panel-a.example", "width": 128, "height": 32})
    assert settings.request_side == 128
    assert settings.port == 4048
    assert settings.endpoint == ("panel-a.example", 4048, 0)
    assert settings.gamma == 0.5
    assert settings.output_enabled is True


def test_the_request_never_exceeds_the_size_sendspin_serves() -> None:
    """A panel larger than 512 pixels on a side is scaled up from a 512 square."""
    settings = settings_from_mapping({"host": "panel-a.example", "width": 800, "height": 100})
    assert settings.request_side == MAX_ARTWORK_SIDE


def test_host_names_differ_only_by_case() -> None:
    """The same controller is not driven twice under a different spelling."""
    settings = settings_from_mapping({"host": " Panel-A.Example ", "segment": 2})
    assert settings.endpoint == ("panel-a.example", 4048, 2)


def test_a_host_with_a_path_is_rejected() -> None:
    """The HTTP hold builds the URL from the host, so a path cannot be smuggled in."""
    with pytest.raises(SettingsError) as err:
        settings_from_mapping({"host": "panel.example/json"})
    assert err.value.translation_key == "host_invalid"


def test_a_missing_host_is_rejected() -> None:
    """There is no panel to send to."""
    with pytest.raises(SettingsError) as err:
        settings_from_mapping({"host": "  "})
    assert err.value.translation_key == "host_required"


def test_a_port_outside_the_udp_range_is_rejected() -> None:
    """The socket address has to be a UDP port."""
    with pytest.raises(SettingsError) as err:
        settings_from_mapping({"host": "panel-a.example", "port": 0})
    assert err.value.translation_key == "port_invalid"


def test_a_reversed_listen_range_is_rejected() -> None:
    """The iterator walks upward, so the first port has to be the lower one."""
    with pytest.raises(SettingsError) as err:
        settings_from_mapping(
            {"host": "panel-a.example", "listen_port_first": 8950, "listen_port_last": 8930}
        )
    assert err.value.translation_key == "listen_range_invalid"


def test_the_default_listen_range_sits_above_the_sendspin_ports() -> None:
    """8927 is the server and 8928 is the usual client listener."""
    settings = settings_from_mapping({"host": "panel-a.example"})
    assert settings.listen_port_first == 8930
    assert settings.listen_port_last == 8950


def test_a_dimension_outside_the_panel_limit_is_rejected() -> None:
    """The stretch target stays within the range the options form allows."""
    with pytest.raises(SettingsError) as err:
        settings_from_mapping({"host": "panel-a.example", "width": 0})
    assert err.value.translation_key == "dimensions_invalid"

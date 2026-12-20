"""The cover is stretched to the panel, then gamma and brightness are applied."""

from __future__ import annotations

import io

from PIL import Image

from provider.frame import render_frame


def _png(*pixels: tuple[int, int, int], size: tuple[int, int] = (1, 1)) -> bytes:
    image = Image.new("RGB", size)
    image.putdata(list(pixels))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_square_cover_is_stretched_to_a_wide_panel() -> None:
    """A square image fills a wide panel by stretching, without black bars."""
    frame = render_frame(_png((255, 0, 0)), 2, 1, brightness=255, gamma=1.0)
    assert frame == bytes((255, 0, 0, 255, 0, 0))


def test_gamma_matches_the_album_art_service_curve() -> None:
    """Gamma 0.5 raises each channel to the power of 2."""
    frame = render_frame(_png((128, 128, 128)), 1, 1, brightness=255, gamma=0.5)
    expected = int(((128 / 255.0) ** 2) * 255)
    assert frame == bytes((expected, expected, expected))


def test_brightness_scales_after_gamma() -> None:
    """Brightness 128 halves a frame that gamma left unchanged."""
    frame = render_frame(_png((200, 100, 0)), 1, 1, brightness=128, gamma=1.0)
    assert frame == bytes((int(200 * 128 / 255), int(100 * 128 / 255), 0))


def test_an_image_larger_than_sendspin_serves_is_refused() -> None:
    """A payload bigger than the 512 square the client asked for is not decoded."""
    image = Image.new("RGB", (513, 513), (1, 2, 3))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    try:
        render_frame(buffer.getvalue(), 1, 1, brightness=255, gamma=1.0)
    except ValueError as err:
        assert "too large" in str(err)
    else:
        raise AssertionError("expected ValueError")


def test_reject_bytes_that_are_not_an_image() -> None:
    """A bad payload is refused before any pixels are invented."""
    try:
        render_frame(b"not an image", 1, 1, brightness=255, gamma=1.0)
    except ValueError as err:
        assert "not an image" in str(err)
    else:
        raise AssertionError("expected ValueError")

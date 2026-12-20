"""Turn a Sendspin artwork image into RGB24 pixels for a panel."""

from __future__ import annotations

import io

from PIL import Image, UnidentifiedImageError

from .constants import MAX_ARTWORK_BYTES, MAX_ARTWORK_PIXELS


def render_frame(
    image_bytes: bytes,
    width: int,
    height: int,
    brightness: int,
    gamma: float,
) -> bytes:
    """
    Stretch a JPEG or PNG to the panel and apply gamma, then brightness.

    Gamma uses the same curve as ha_ddp2wled: each channel is raised to ``1/gamma``.
    Brightness then scales the result. 255 leaves it unchanged.

    :param image_bytes: Encoded image from the artwork channel.
    :param width: Panel width in pixels.
    :param height: Panel height in pixels.
    :param brightness: Scale from 0 to 255.
    :param gamma: Curve exponent denominator. 1 leaves the pixels unchanged.
    :returns: RGB24 bytes in row-major order, ``width * height * 3`` long.
    :raises ValueError: The bytes are not an image.
    """
    if len(image_bytes) > MAX_ARTWORK_BYTES:
        raise ValueError("Artwork is too large.")
    try:
        with Image.open(io.BytesIO(image_bytes)) as source:
            if source.width * source.height > MAX_ARTWORK_PIXELS:
                raise ValueError("Artwork is too large.")
            image = source.convert("RGB")
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError) as err:
        if str(err) == "Artwork is too large.":
            raise
        raise ValueError("Artwork is not an image.") from err
    if image.size != (width, height):
        image = image.resize((width, height), Image.Resampling.LANCZOS)
    if gamma != 1.0:
        image = image.point(_gamma_table(gamma) * 3)
    if brightness != 255:
        factor = brightness / 255.0
        image = image.point(lambda value: int(value * factor))
    return image.tobytes()


def _gamma_table(gamma: float) -> list[int]:
    """Return the 256-entry curve ha_ddp2wled applies for this gamma."""
    exponent = 1.0 / gamma
    return [min(255, int(((index / 255.0) ** exponent) * 255)) for index in range(256)]

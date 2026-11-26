"""Preparing a chat picture for sending: JPEG/PNG within the limits, the original untouched."""

from __future__ import annotations

import io
import os

import pytest
from PIL import Image

from src.modules.llm_providers.errors import IMAGE_UNFITTABLE, IMAGE_UNREADABLE
from src.modules.llm_providers.services.images import (
    ImageLimits,
    ImageRefused,
    image_size,
    prepare_image,
)
from tests.modules.llm_providers.conftest import image_bytes

pytestmark = pytest.mark.pure


def _decoded(data: bytes) -> Image.Image:
    image = Image.open(io.BytesIO(data))
    image.load()
    return image


def test_png_within_limits_goes_byte_for_byte():
    data = image_bytes((64, 48), fmt="PNG")

    prepared = prepare_image(data, ImageLimits())

    assert prepared.media_type == "image/png"
    assert prepared.data == data


def test_a_big_jpeg_is_scaled_to_the_max_side_keeping_proportions():
    data = image_bytes((4000, 1000), fmt="JPEG")

    prepared = prepare_image(data, ImageLimits(max_side=1000))

    assert prepared.media_type == "image/jpeg"
    assert _decoded(prepared.data).size == (1000, 250)


@pytest.mark.parametrize("fmt", ["WEBP", "GIF", "BMP"])
def test_formats_the_provider_does_not_take_are_reencoded(fmt):
    prepared = prepare_image(image_bytes((80, 60), fmt=fmt), ImageLimits())

    assert prepared.media_type in ("image/jpeg", "image/png")
    assert _decoded(prepared.data).format in ("JPEG", "PNG")
    assert _decoded(prepared.data).size == (80, 60)


def test_transparency_is_kept_as_png():
    prepared = prepare_image(image_bytes((80, 60), fmt="WEBP", mode="RGBA"), ImageLimits())

    assert prepared.media_type == "image/png"
    assert _decoded(prepared.data).mode in ("RGBA", "LA", "P")


def test_exif_rotation_is_moved_into_the_pixels():
    """A phone shot keeps its rotation in EXIF; re-encoding loses EXIF — the rotation must go into
    the pixels themselves, or the model sees the picture on its side."""
    exif = Image.Exif()
    exif[0x0112] = 6  # rotate 90° clockwise
    data = image_bytes((120, 40), fmt="JPEG", exif=exif)

    prepared = prepare_image(data, ImageLimits())

    assert prepared.data != data
    assert _decoded(prepared.data).size == (40, 120)


def test_noise_that_does_not_fit_is_squeezed_until_it_does():
    """Noise does not compress by quality — what is left is shrinking, and the result must fit."""
    noise = Image.frombytes("RGB", (1500, 1500), os.urandom(1500 * 1500 * 3))
    buffer = io.BytesIO()
    noise.save(buffer, format="PNG")
    limits = ImageLimits(max_side=2048, max_mb=0.25)

    prepared = prepare_image(buffer.getvalue(), limits)

    assert len(prepared.data) <= limits.max_bytes
    assert max(_decoded(prepared.data).size) < 1500


def test_a_png_with_alpha_too_heavy_for_png_falls_back_to_jpeg():
    noise = Image.frombytes("RGBA", (900, 900), os.urandom(900 * 900 * 4))
    buffer = io.BytesIO()
    noise.save(buffer, format="PNG")

    prepared = prepare_image(buffer.getvalue(), ImageLimits(max_mb=0.25))

    assert prepared.media_type == "image/jpeg"
    assert len(prepared.data) <= ImageLimits(max_mb=0.25).max_bytes


@pytest.mark.parametrize("data", [b"", b"not an image at all", b"\x89PNG\r\n\x1a\n broken"])
def test_bytes_that_are_not_a_picture_are_refused_with_their_code(data):
    with pytest.raises(ImageRefused) as prepared:
        prepare_image(data, ImageLimits())
    with pytest.raises(ImageRefused) as measured:
        image_size(data)

    assert (prepared.value.code, prepared.value.params) == (IMAGE_UNREADABLE, {})
    assert measured.value.code == IMAGE_UNREADABLE


def test_a_picture_that_cannot_fit_names_the_limit_and_the_smallest_side():
    """A weight limit below what even a 256 px side needs: the refusal carries the numbers the
    interface words, as strings and integers only."""
    noise = Image.frombytes("RGB", (1200, 1200), os.urandom(1200 * 1200 * 3))
    buffer = io.BytesIO()
    noise.save(buffer, format="PNG")

    with pytest.raises(ImageRefused) as refused:
        prepare_image(buffer.getvalue(), ImageLimits(max_mb=0.001))

    assert refused.value.code == IMAGE_UNFITTABLE
    assert refused.value.params == {"max_mb": "0.001", "min_side": 256}


def test_limits_convert_megabytes_to_bytes():
    limits = ImageLimits(upload_max_mb=20, max_mb=4.0)

    assert limits.upload_max_bytes == 20 * 1024 * 1024
    assert limits.max_bytes == 4 * 1024 * 1024

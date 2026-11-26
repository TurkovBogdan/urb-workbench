"""Chat pictures: the check on intake and the preparation for sending to the model.

The original lies in the storage as it came, and the model gets a derivative made at the moment of
a turn: its limits are the module's settings, and changing a limit touches old chats too without
touching the files themselves. The derivative is not cached — recompressing a few pictures costs
milliseconds, and a cache would need its own cleanup.

Providers (xAI first) take only JPEG and PNG. So everything else — WebP, GIF, a BMP from the
clipboard — is re-encoded, while a JPEG/PNG that already fits the limits goes byte for byte.
Transparency is kept in PNG; a PNG that does not fit is flattened onto white and goes as JPEG — the
model needs to make the picture out more than it needs its alpha channel.
"""

from __future__ import annotations

import io
from dataclasses import dataclass

from PIL import Image, ImageOps, UnidentifiedImageError

from src.core.api.errors import ErrorParams
from src.modules.llm_providers.errors import IMAGE_UNFITTABLE, IMAGE_UNREADABLE

_BYTES_PER_MB = 1024 * 1024
_SENT_AS_IS = {"JPEG": "image/jpeg", "PNG": "image/png"}
_JPEG_QUALITIES = (90, 80, 70)
_SHRINK_STEP = 0.75
_MIN_SIDE = 256
_EXIF_ORIENTATION = 0x0112


class ImageRefused(ValueError):
    """The picture cannot be taken or prepared; ``code`` and ``params`` word it for the interface,
    the text for the log and the model."""

    def __init__(self, message: str, *, code: str, params: ErrorParams | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.params: ErrorParams = params or {}


@dataclass(frozen=True)
class ImageLimits:
    max_per_message: int = 4
    upload_max_mb: int = 20
    max_side: int = 2048
    max_mb: float = 4.0

    @property
    def upload_max_bytes(self) -> int:
        return self.upload_max_mb * _BYTES_PER_MB

    @property
    def max_bytes(self) -> int:
        return int(self.max_mb * _BYTES_PER_MB)


@dataclass(frozen=True)
class PreparedImage:
    media_type: str
    data: bytes


def _open(data: bytes) -> Image.Image:
    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except (UnidentifiedImageError, OSError) as exc:
        raise ImageRefused("The file does not read as a picture", code=IMAGE_UNREADABLE) from exc
    return image


def image_size(data: bytes) -> tuple[int, int]:
    """The width and height of a taken picture; what does not decode refuses."""
    image = _open(data)
    return image.size


def _has_alpha(image: Image.Image) -> bool:
    return image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info)


def _encode_png(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


def _encode_jpeg(image: Image.Image, quality: int) -> bytes:
    if _has_alpha(image):
        background = Image.new("RGB", image.size, "white")
        background.paste(image.convert("RGBA"), mask=image.convert("RGBA").getchannel("A"))
        image = background
    buffer = io.BytesIO()
    image.convert("RGB").save(buffer, format="JPEG", quality=quality, optimize=True)
    return buffer.getvalue()


def _fitting(image: Image.Image, max_bytes: int) -> PreparedImage | None:
    if _has_alpha(image):
        png = _encode_png(image)
        if len(png) <= max_bytes:
            return PreparedImage("image/png", png)
    for quality in _JPEG_QUALITIES:
        jpeg = _encode_jpeg(image, quality)
        if len(jpeg) <= max_bytes:
            return PreparedImage("image/jpeg", jpeg)
    return None


def prepare_image(data: bytes, limits: ImageLimits) -> PreparedImage:
    """The original → what goes to the model: JPEG/PNG no bigger than ``max_side`` and
    ``max_bytes``."""
    image = _open(data)
    rotated = image.getexif().get(_EXIF_ORIENTATION, 1) != 1
    as_is = _SENT_AS_IS.get(image.format or "")
    if (
        as_is
        and not rotated
        and max(image.size) <= limits.max_side
        and len(data) <= limits.max_bytes
    ):
        return PreparedImage(as_is, data)

    # The first frame is all the model sees of an animation; the EXIF rotation moves into the
    # pixels, because re-encoding does not keep EXIF.
    image = ImageOps.exif_transpose(image)
    if max(image.size) > limits.max_side:
        image.thumbnail((limits.max_side, limits.max_side), Image.Resampling.LANCZOS)
    while True:
        prepared = _fitting(image, limits.max_bytes)
        if prepared is not None:
            return prepared
        width, height = image.size
        if max(width, height) * _SHRINK_STEP < _MIN_SIDE:
            raise ImageRefused(
                f"The picture does not fit into {limits.max_mb:g} MB even at a side of {_MIN_SIDE} px",
                code=IMAGE_UNFITTABLE,
                params={"max_mb": f"{limits.max_mb:g}", "min_side": _MIN_SIDE},
            )
        image = image.resize(
            (max(1, int(width * _SHRINK_STEP)), max(1, int(height * _SHRINK_STEP))),
            Image.Resampling.LANCZOS,
        )


__all__ = ["ImageLimits", "ImageRefused", "PreparedImage", "image_size", "prepare_image"]

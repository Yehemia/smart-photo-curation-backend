from __future__ import annotations

from io import BytesIO

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError


class PermanentProcessingError(Exception):
    """Raised when an input image is invalid, corrupt, or missing permanently."""


def decode_oriented_rgb(raw_bytes: bytes) -> tuple[Image.Image, int, int]:
    if not raw_bytes:
        raise PermanentProcessingError("Empty image payload")

    try:
        with Image.open(BytesIO(raw_bytes)) as img:
            oriented = ImageOps.exif_transpose(img)
            rgb_image = oriented.convert("RGB")
            rgb_image.load()
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise PermanentProcessingError(f"Invalid or corrupted image file: {exc}") from exc

    width, height = rgb_image.size
    if width <= 0 or height <= 0:
        raise PermanentProcessingError("Image has zero dimensions")
    return rgb_image, width, height


def generate_webp_thumbnail(
    rgb_image: Image.Image,
    *,
    max_size: int = 512,
    quality: int = 80,
) -> bytes:
    thumb = rgb_image.copy()
    thumb.thumbnail((max_size, max_size), Image.Resampling.LANCZOS)
    buffer = BytesIO()
    thumb.save(buffer, format="WEBP", quality=quality, method=4)
    return buffer.getvalue()


def rgb_pil_to_bgr_array(rgb_image: Image.Image) -> np.ndarray:
    rgb_array = np.asarray(rgb_image, dtype=np.uint8)
    return rgb_array[:, :, ::-1].copy()

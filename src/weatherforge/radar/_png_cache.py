"""Validation for radar PNGs stored in the local cache."""

from io import BytesIO
from pathlib import Path

from PIL import Image


def validate_png(data: bytes, size: tuple[int, int]) -> None:
    with Image.open(BytesIO(data)) as image:
        if image.format != "PNG" or image.size != size:
            raise ValueError("Invalid radar PNG format or size")
        image.verify()


def read_png(path: Path, size: tuple[int, int] = (256, 256)) -> bytes | None:
    try:
        data = path.read_bytes()
        validate_png(data, size)
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        return None
    return data

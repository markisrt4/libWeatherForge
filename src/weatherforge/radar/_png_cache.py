"""! @brief Validation for radar PNGs stored in the local cache."""

from io import BytesIO
from pathlib import Path

from PIL import Image


def validate_png(data: bytes, size: tuple[int, int]) -> None:
    """! @brief Check the format, dimensions, and integrity of an encoded radar tile.

    @param data Encoded image bytes to inspect.
    @param size Expected width and height in pixels.
    @exception ValueError If the image format or dimensions do not match.
    @exception OSError If Pillow cannot open or verify the image.
    """
    with Image.open(BytesIO(data)) as image:
        if image.format != "PNG" or image.size != size:
            raise ValueError("Invalid radar PNG format or size")
        image.verify()


def read_png(path: Path, size: tuple[int, int] = (256, 256)) -> bytes | None:
    """! @brief Read a cached PNG only if its size and contents are usable.

    @param path Local path of the cached tile.
    @param size Expected width and height in pixels.
    @return Valid PNG bytes, or None for a missing, unreadable, or invalid image.
    """
    try:
        data = path.read_bytes()
        validate_png(data, size)
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        return None
    return data

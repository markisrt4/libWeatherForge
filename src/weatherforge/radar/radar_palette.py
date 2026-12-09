# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Radar palettes for PNG tile rendering."""

from enum import StrEnum
from io import BytesIO
from typing import cast

from PIL import Image


class RadarPalette(StrEnum):
    """! @brief Supported reflectivity color palettes."""

    UNIVERSAL = "universal"
    CLASSIC = "classic"


# Representative points from RainViewer's published Universal Blue dBZ table.
# The classic output follows the familiar NEXRAD-style intensity progression.
UNIVERSAL_DBZ = (
    (0, (130, 123, 105)),
    (5, (146, 136, 113)),
    (10, (206, 192, 135)),
    (15, (136, 221, 238)),
    (20, (0, 163, 224)),
    (25, (0, 119, 170)),
    (30, (0, 85, 136)),
    (35, (255, 238, 0)),
    (40, (255, 170, 0)),
    (45, (255, 68, 0)),
    (50, (193, 0, 0)),
    (55, (255, 170, 255)),
    (60, (255, 119, 255)),
    (65, (255, 255, 255)),
)


def _classic_color(dbz: int, alpha: int) -> tuple[int, int, int, int]:
    if dbz < 5:
        return 0, 0, 0, 0
    if dbz < 20:
        return 0, 236, 0, alpha
    if dbz < 30:
        return 0, 200, 0, alpha
    if dbz < 35:
        return 0, 145, 0, alpha
    if dbz < 40:
        return 255, 255, 0, alpha
    if dbz < 45:
        return 255, 165, 0, alpha
    if dbz < 50:
        return 255, 0, 0, alpha
    if dbz < 55:
        return 190, 0, 0, alpha
    if dbz < 60:
        return 255, 0, 255, alpha
    if dbz < 65:
        return 160, 0, 200, alpha
    return 255, 255, 255, alpha


def _nearest_dbz(red: int, green: int, blue: int) -> int:
    return min(
        UNIVERSAL_DBZ,
        key=lambda item: (
            (red - item[1][0]) ** 2 + (green - item[1][1]) ** 2 + (blue - item[1][2]) ** 2
        ),
    )[0]


def recolor_classic(source: bytes) -> bytes:
    """! @brief Translate a Universal Blue PNG into an ORC classic radar palette.

    @param source Encoded source PNG using Universal Blue reflectivity colors.
    @return Classic RGBA PNG bytes, with input alpha preserved.
    @exception OSError If the source image cannot be decoded.
    """
    with Image.open(BytesIO(source)) as image:
        rgba = image.convert("RGBA")
        pixels = []
        pixels_rgba = cast(tuple[tuple[int, int, int, int], ...], rgba.get_flattened_data())
        for red, green, blue, alpha in pixels_rgba:
            if alpha == 0:
                pixels.append((red, green, blue, alpha))
            else:
                pixels.append(_classic_color(_nearest_dbz(red, green, blue), alpha))
        rgba.putdata(pixels)
        output = BytesIO()
        rgba.save(output, format="PNG", optimize=True)
        return output.getvalue()

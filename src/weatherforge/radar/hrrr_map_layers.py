# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Render HRRR temperature and wind-speed fields as PNG tiles."""

import math
from io import BytesIO
from itertools import pairwise
from typing import cast
from urllib.parse import parse_qs, urlparse

from PIL import Image

from weatherforge.radar.hrrr_tiles import HrrrTileSource
from weatherforge.radar_provider_if import RadarFrame

TEMPERATURE_COLORS = (
    (-30, (98, 61, 166)),
    (-10, (47, 102, 190)),
    (0, (71, 187, 226)),
    (10, (87, 194, 128)),
    (20, (242, 219, 82)),
    (30, (243, 140, 53)),
    (40, (205, 58, 67)),
)
WIND_COLORS = (
    (0, (62, 151, 187)),
    (5, (94, 194, 146)),
    (10, (241, 221, 89)),
    (15, (244, 145, 64)),
    (25, (209, 62, 98)),
    (40, (146, 76, 192)),
)


def color_model_layer(data: bytes, kind: str, secondary: bytes | None = None) -> bytes:
    """! @brief Render a numeric field as a continuous temperature or wind-speed heatmap.

    @param data Raw 256-by-256 numeric TIFF, in Celsius for temperature or m/s for eastward wind.
    @param kind Rendering mode, either temperature or wind.
    @param secondary Matching northward wind component as a numeric TIFF in meters per second.
    @return RGBA PNG heatmap with transparent pixels where values are missing or invalid.
    @exception ValueError If the layer, numeric tile shape or mode, or wind inputs are invalid.
    """
    if kind not in {"temperature", "wind"}:
        raise ValueError("Unsupported model layer")

    def pixels(raw: bytes) -> list[float]:
        with Image.open(BytesIO(raw)) as image:
            if image.mode not in ("F", "I", "I;16", "I;16B", "I;16L") or image.size != (256, 256):
                raise ValueError("HRRR layer did not produce a raw 256x256 numeric tile")
            return list(cast(tuple[float, ...], image.get_flattened_data()))

    values = pixels(data)
    if kind == "wind":
        if secondary is None:
            raise ValueError("Wind speed needs both vector components")
        north = pixels(secondary)
        values = [
            math.hypot(u, v)
            if math.isfinite(u) and math.isfinite(v) and abs(u) <= 200 and abs(v) <= 200
            else float("nan")
            for u, v in zip(values, north, strict=True)
        ]
    table = TEMPERATURE_COLORS if kind == "temperature" else WIND_COLORS
    colors = []
    for value in values:
        valid = math.isfinite(value) and (
            -100 <= value <= 70 if kind == "temperature" else 0 <= value <= 200
        )
        if not valid:
            colors.append((0, 0, 0, 0))
            continue
        lower, upper = table[0], table[-1]
        for a, b in pairwise(table):
            if value <= b[0]:
                lower, upper = a, b
                break
        fraction = max(0, min(1, (value - lower[0]) / (upper[0] - lower[0])))
        red, green, blue = (
            round(a + fraction * (b - a)) for a, b in zip(lower[1], upper[1], strict=True)
        )
        colors.append((red, green, blue, 255))
    image = Image.new("RGBA", (256, 256))
    image.putdata(colors)
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def render_model_layer(frame: RadarFrame, source: HrrrTileSource, z: int, x: int, y: int) -> bytes:
    """! @brief Resolve the frame's fields through the shared HRRR tile source.

    @param frame HRRR layer frame containing one temperature or two wind field references.
    @param source Shared numeric tile source that downloads, decodes, and caches the model fields.
    @param z XYZ zoom level within the frame's supported range.
    @param x Zero-based tile column, increasing east from the western edge.
    @param y Zero-based tile row, increasing south from the northern edge.
    @return PNG bytes for the requested weather layer and XYZ tile.
    @exception ValueError If the frame, zoom, fields, or tile coordinates are invalid.
    """
    reference = urlparse(frame.tile_url)
    params = parse_qs(reference.query)
    kind = params.get("kind", [""])[0]
    element = params.get("element", [""])[0]
    if reference.scheme != "orc-hrrr-layer" or z > frame.max_zoom:
        raise ValueError("Invalid HRRR model layer frame or zoom")
    secondary = None
    if kind == "wind" and element == "UGRD":
        secondary = params.get("secondary", [""])[0]
        north = urlparse(secondary)
        if (
            north.scheme != reference.scheme
            or north.netloc != reference.netloc
            or north.path != reference.path
            or parse_qs(north.query).get("element") != ["VGRD"]
        ):
            raise ValueError("Wind speed needs matching HRRR vector components")
    elif kind != "temperature" or element != "TMP":
        raise ValueError("Invalid HRRR model layer field")
    return color_model_layer(
        source.tile(frame.tile_url, z, x, y),
        kind,
        source.tile(secondary, z, x, y) if secondary is not None else None,
    )

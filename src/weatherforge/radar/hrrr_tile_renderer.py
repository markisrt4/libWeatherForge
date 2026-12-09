"""! @brief Render and cache HRRR reflectivity PNG tiles."""

from hashlib import sha256
from pathlib import Path
from threading import Lock
from typing import Protocol

from weatherforge._atomic_cache import write_atomic
from weatherforge.radar._png_cache import read_png
from weatherforge.radar.hrrr_tiles import color_hrrr_reflectivity, tile_bounds
from weatherforge.radar.radar_palette import UNIVERSAL_DBZ, RadarPalette, recolor_classic
from weatherforge.radar_provider_if import RadarFrame


class _NumericTileSource(Protocol):
    """! @brief Define numeric HRRR tile retrieval independently of PNG coloring and caching."""

    def tile(self, template: str, z: int, x: int, y: int) -> bytes:
        """! @brief Retrieve the numeric reflectivity field for one XYZ tile.

        @param self Numeric tile source implementing the renderer contract.
        @param template HRRR field reference carrying the archive URL and byte range.
        @param z XYZ zoom level from 0 through 9.
        @param x Zero-based tile column, increasing east from the western edge.
        @param y Zero-based tile row, increasing south from the northern edge.
        @return Raw single-band Web Mercator TIFF bytes containing reflectivity.
        """
        ...


class HrrrTileRenderer:
    """! @brief Render a discovered HRRR frame using a caller-supplied numeric tile source."""

    def __init__(self, cache_root: str | Path, source: _NumericTileSource) -> None:
        """! @brief Configure PNG rendering and a disk cache for HRRR reflectivity.

        @param self HRRR radar renderer.
        @param cache_root Directory for rendered tiles, keyed by frame, XYZ coordinates, and
            palette.
        @param source Caller-managed adapter supplying numeric reflectivity tiles.
        """
        self._root = Path(cache_root)
        self._source = source
        self._lock = Lock()

    def render(
        self,
        frame: RadarFrame,
        z: int,
        x: int,
        y: int,
        palette: RadarPalette = RadarPalette.UNIVERSAL,
    ) -> bytes:
        """! @brief Return a PNG for the frame, coordinates, and requested palette.

        The renderer serializes cache lookup and writes for this instance. Cache misses
        first render a Universal PNG, which can also be reused for the Classic palette.

        @param self HRRR radar renderer.
        @param frame HRRR reflectivity frame containing the numeric field reference.
        @param z XYZ zoom level within the frame's supported range.
        @param x Zero-based tile column, increasing east from the western edge.
        @param y Zero-based tile row, increasing south from the northern edge.
        @param palette Requested color mapping for valid reflectivity.
        @return Encoded PNG bytes, with transparent pixels where reflectivity is below the display
            threshold or invalid.
        @exception ValueError If the coordinates, frame, or numeric tile are invalid.
        @exception OSError If cache publication fails.
        """
        tile_bounds(z, x, y)
        if z > frame.max_zoom or not frame.tile_url.startswith("orc-hrrr://"):
            raise ValueError("invalid HRRR radar frame or zoom")
        key = sha256(frame.tile_url.encode()).hexdigest()
        directory = self._root / key / str(z) / str(x) / str(y)
        universal_path = directory / "universal.png"
        target = directory / f"{palette.value}.png"
        with self._lock:
            cached = read_png(target)
            if cached is not None:
                return cached
            universal = read_png(universal_path) if target != universal_path else None
            if universal is None:
                numeric = self._source.tile(frame.tile_url, z, x, y)
                universal = color_hrrr_reflectivity(numeric, UNIVERSAL_DBZ)
                write_atomic(universal_path, universal)
            if palette is RadarPalette.UNIVERSAL:
                return universal
            classic = recolor_classic(universal)
            write_atomic(target, classic)
            return classic

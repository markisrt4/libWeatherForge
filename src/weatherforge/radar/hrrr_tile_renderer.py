"""Render and cache HRRR reflectivity PNG tiles."""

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
    def tile(self, template: str, z: int, x: int, y: int) -> bytes: ...


class HrrrTileRenderer:
    """Render a discovered HRRR frame using a caller-supplied numeric tile source."""

    def __init__(self, cache_root: str | Path, source: _NumericTileSource) -> None:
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
        """Return a PNG for the frame, coordinates, and requested palette."""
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

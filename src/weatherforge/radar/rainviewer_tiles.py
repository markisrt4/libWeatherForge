"""Download and cache RainViewer radar PNGs."""

from hashlib import sha256
from pathlib import Path
from threading import Lock
from urllib.parse import urlsplit

import requests

from weatherforge._atomic_cache import write_atomic
from weatherforge.radar._png_cache import read_png, validate_png
from weatherforge.radar.radar_palette import RadarPalette, recolor_classic
from weatherforge.radar_provider_if import RadarFrame


class RainViewerTileSource:
    """Cache the original PNG and derive Classic colors on demand."""

    def __init__(
        self,
        cache_root: str | Path,
        *,
        session: requests.Session | None = None,
        timeout_seconds: float = 10,
        tile_size: int = 256,
    ) -> None:
        if tile_size not in (256, 512):
            raise ValueError("RainViewer tile size must be 256 or 512")
        self._root = Path(cache_root)
        self._size = (tile_size, tile_size)
        self._owns_session = session is None
        self._session = session if session is not None else requests.Session()
        self._timeout = timeout_seconds
        self._lock = Lock()

    def close(self) -> None:
        """Release the connection pool owned by this source."""
        if self._owns_session:
            self._session.close()

    def render(
        self,
        frame: RadarFrame,
        z: int,
        x: int,
        y: int,
        palette: RadarPalette = RadarPalette.UNIVERSAL,
    ) -> bytes:
        """Return a valid PNG. A failed fetch can be retried on the next call."""
        if not (0 <= z <= min(frame.max_zoom, 7) and 0 <= x < 2**z and 0 <= y < 2**z):
            raise ValueError("Invalid RainViewer tile coordinates")
        url = frame.tile_url.format(z=z, x=x, y=y)
        parsed = urlsplit(url)
        if parsed.scheme != "https" or not parsed.hostname:
            raise ValueError("RainViewer tile URL must use HTTPS")
        key = sha256(url.encode()).hexdigest()
        directory = self._root / key
        source_path = directory / "universal.png"
        target = directory / f"{palette.value}.png"
        with self._lock:
            cached = read_png(target, self._size)
            if cached is not None:
                return cached
            source = read_png(source_path, self._size) if target != source_path else None
            if source is None:
                response = self._session.get(url, timeout=self._timeout)
                try:
                    response.raise_for_status()
                    source = response.content
                    validate_png(source, self._size)
                finally:
                    response.close()
                write_atomic(source_path, source)
            if palette is RadarPalette.UNIVERSAL:
                return source
            colored = recolor_classic(source)
            write_atomic(target, colored)
            return colored

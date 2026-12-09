# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Download one HRRR GRIB field, decode with GDAL, and render map tiles."""

import json
import math
import re
import shutil
import subprocess
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from typing import TypedDict, cast
from urllib.parse import parse_qs, urlparse

import requests
from PIL import Image

from weatherforge.providers.hrrr_radar import HrrrRadarProvider


def check_gdal_tools() -> None:
    """! @brief Require native tools packaged by Termux, without Python GDAL bindings.

    @exception RuntimeError If a required utility or its GRIB decoder is unavailable.
    @exception subprocess.TimeoutExpired If the GDAL format probe exceeds 20 seconds.
    """
    for tool in ("gdal_translate", "gdalwarp", "gdalinfo"):
        if shutil.which(tool) is None:
            raise RuntimeError("HRRR needs GDAL; in Termux run: pkg install -y gdal")
    result = subprocess.run(
        ["gdalinfo", "--formats"], capture_output=True, text=True, timeout=20, check=False
    )
    if result.returncode or not re.search(r"^\s*GRIB\s", result.stdout, re.MULTILINE):
        raise RuntimeError("Installed GDAL does not provide the GRIB decoder required for HRRR")


def tile_bounds(z: int, x: int, y: int) -> tuple[float, float, float, float]:
    """! @brief Return an XYZ tile's EPSG:3857 bounds.

    @param z XYZ zoom level from 0 through 9.
    @param x Zero-based tile column, increasing east from the western edge.
    @param y Zero-based tile row, increasing south from the northern edge.
    @return Left, bottom, right, and top coordinates in Web Mercator meters.
    @exception ValueError If the zoom, column, or row is outside the tile grid.
    """
    if not (0 <= z <= 9 and 0 <= x < 2**z and 0 <= y < 2**z):
        raise ValueError("invalid HRRR tile coordinates")
    extent = 20037508.342789244
    span = 2 * extent / 2**z
    left, top = -extent + x * span, extent - y * span
    return left, top - span, left + span, top


def location_tile(latitude: float, longitude: float, zoom: int = 7) -> tuple[int, int, int]:
    """! @brief Return the XYZ tile containing a geographic location.

    @param latitude Latitude in decimal degrees north within Web Mercator coverage.
    @param longitude Longitude in decimal degrees east from -180 through 180.
    @param zoom XYZ zoom level from 0 through 9.
    @return Zoom, column, and row of the containing tile, clamped at the grid edges.
    @exception ValueError If the location is non-finite, outside the grid, or the zoom is invalid.
    """
    if not (
        math.isfinite(latitude)
        and math.isfinite(longitude)
        and -85.05112878 <= latitude <= 85.05112878
        and -180 <= longitude <= 180
        and 0 <= zoom <= 9
    ):
        raise ValueError("invalid diagnostic location")
    count = 2**zoom
    x = min(count - 1, int((longitude + 180) / 360 * count))
    lat = math.radians(latitude)
    y = min(count - 1, max(0, int((1 - math.asinh(math.tan(lat)) / math.pi) / 2 * count)))
    return zoom, x, y


class ReflectivitySummary(TypedDict):
    """! @brief Summarize pixel coverage and visible reflectivity in one numeric tile.

    max_dbz is in dBZ and is None when no pixel is covered.
    """

    total: int
    covered: int
    visible: int
    max_dbz: float | None


def reflectivity_summary(data: bytes) -> ReflectivitySummary:
    """! @brief Count covered and visible-reflectivity pixels separately from missing data.

    @param data Encoded single-band numeric image containing reflectivity in dBZ.
    @return Counts of all pixels, valid covered pixels, pixels at or above 5 dBZ, and the covered
        maximum in dBZ.
    @exception ValueError If the decoded tile is not a supported numeric image.
    """
    with Image.open(BytesIO(data)) as image:
        if image.mode not in ("F", "I", "I;16", "I;16B", "I;16L"):
            raise ValueError("HRRR did not produce raw single-band reflectivity")
        covered, visible, maximum = 0, 0, None
        for value in cast(tuple[float, ...], image.get_flattened_data()):
            if math.isfinite(value) and -100 <= value <= 95:
                covered += 1
                visible += value >= 5
                maximum = value if maximum is None else max(maximum, value)
        return {
            "total": image.width * image.height,
            "covered": covered,
            "visible": visible,
            "max_dbz": maximum,
        }


class HrrrTileSource:
    """! @brief Cache decoded fields and serialize native work to limit phone memory use."""

    def __init__(
        self, cache_root: str | Path, session: requests.Session, timeout: float = 30
    ) -> None:
        """! @brief Configure on-demand HRRR download, decoding, and numeric tile extraction.

        @param self HRRR numeric tile source.
        @param cache_root Directory for GRIB2 fields and decoded rasters grouped by run and lead
            time.
        @param session Caller-owned HTTP session for ranged archive requests.
        @param timeout Requests timeout for downloading a field, in seconds.
        """
        self._root = Path(cache_root)
        self._session = session
        self._timeout = timeout
        self._lock = Lock()
        self._checked = False

    @staticmethod
    def _run(arguments: list[str]) -> str:
        try:
            result = subprocess.run(
                arguments, capture_output=True, text=True, timeout=180, check=False
            )
        except subprocess.TimeoutExpired as error:
            raise RuntimeError("HRRR GDAL processing timed out") from error
        if result.returncode:
            raise RuntimeError(f"HRRR GDAL processing failed: {result.stderr[-1000:]}")
        return result.stdout

    def _download(self, url: str, start: int, end: int | None) -> bytes:
        response = self._session.get(
            url,
            headers={"Range": f"bytes={start}-{'' if end is None else end}"},
            timeout=self._timeout,
            stream=True,
        )
        try:
            response.raise_for_status()
            if response.status_code != 206:
                raise RuntimeError(
                    "NOAA did not honor the field byte range; refusing a full HRRR download"
                )
            match = re.fullmatch(
                r"bytes (\d+)-(\d+)/(\d+)", response.headers.get("Content-Range", "")
            )
            if not match or int(match[1]) != start or (end is not None and int(match[2]) != end):
                raise RuntimeError("NOAA returned a different HRRR byte range")
            chunks, size = [], 0
            for chunk in response.iter_content(128 * 1024):
                size += len(chunk)
                if size > 16 * 1024 * 1024:
                    raise RuntimeError("HRRR reflectivity field exceeds the 16 MB download limit")
                chunks.append(chunk)
            data = b"".join(chunks)
            if (
                len(data) < 20
                or data[:4] != b"GRIB"
                or data[7] != 2
                or data[-4:] != b"7777"
                or int.from_bytes(data[8:16], "big") != len(data)
                or len(data) != int(match[2]) - start + 1
            ):
                raise RuntimeError(
                    "NOAA returned an incomplete or invalid GRIB2 reflectivity field"
                )
            return data
        finally:
            response.close()

    def tile(self, template: str, z: int, x: int, y: int) -> bytes:
        """! @brief Return a numeric TIFF tile in Web Mercator for subsequent coloring.

        The source reuses cached decoded rasters and serializes GDAL work within this instance.

        @param self HRRR numeric tile source.
        @param template HRRR field reference containing a run, lead time, archive URL, and byte
            range.
        @param z XYZ zoom level from 0 through 9.
        @param x Zero-based tile column, increasing east from the western edge.
        @param y Zero-based tile row, increasing south from the northern edge.
        @return Raw 256-by-256 Web Mercator TIFF bytes for the requested field.
        @exception ValueError If tile coordinates or the field reference are invalid.
        @exception RuntimeError If GDAL or the ranged GRIB2 response cannot supply a usable field.
        @exception requests.RequestException If the archive request fails.
        @exception OSError If a native process or cache file cannot be accessed.
        """
        bounds = tile_bounds(z, x, y)
        parsed = urlparse(template)
        params = parse_qs(parsed.query, keep_blank_values=True)
        url = params.get("url", [""])[0]
        lead = parsed.path.strip("/").split("/")[0]
        if (
            parsed.scheme not in {"orc-hrrr", "orc-hrrr-layer"}
            or not re.fullmatch(r"\d{10}", parsed.netloc)
            or not re.fullmatch(r"f\d{2}", lead)
            or not url.startswith(f"{HrrrRadarProvider.ARCHIVE}/hrrr.")
        ):
            raise ValueError("invalid HRRR forecast field URL")
        element = params.get("element", ["REFC"])[0]
        fields = {
            "REFC": ("reflectivity", "0-EATM"),
            "TMP": ("temperature", "2-HTGL"),
            "UGRD": ("wind-u", "10-HTGL"),
            "VGRD": ("wind-v", "10-HTGL"),
        }
        if element not in fields:
            raise ValueError("unsupported HRRR field")
        name, short_name = fields[element]
        start = int(params.get("start", ["-1"])[0])
        end_text = params.get("end", [""])[0]
        end = int(end_text) if end_text else None
        if start < 0 or (end is not None and end < start):
            raise ValueError("invalid HRRR reflectivity byte range")
        with self._lock:
            if not self._checked:
                check_gdal_tools()
                self._checked = True
            directory = self._root / parsed.netloc / lead
            directory.mkdir(parents=True, exist_ok=True)
            raster = directory / f"{name}.tif"
            if not raster.is_file():
                field = directory / f"{name}.grib2"
                if not field.is_file():
                    temporary = field.with_suffix(".tmp")
                    temporary.write_bytes(self._download(url, start, end))
                    temporary.replace(field)
                metadata = json.loads(
                    self._run(
                        ["gdalinfo", "--config", "GRIB_NORMALIZE_UNITS", "YES", "-json", str(field)]
                    )
                )
                bands = metadata.get("bands", [])
                attributes = bands[0].get("metadata", {}).get("", {}) if len(bands) == 1 else {}
                run_time = int(
                    datetime.strptime(parsed.netloc, "%Y%m%d%H").replace(tzinfo=UTC).timestamp()
                )
                expected_time = run_time + int(lead[1:]) * 3600
                if (
                    attributes.get("GRIB_ELEMENT") != element
                    or attributes.get("GRIB_SHORT_NAME") != short_name
                    or int(attributes.get("GRIB_VALID_TIME", "-1")) != expected_time
                ):
                    detail = (
                        "not composite reflectivity"
                        if element == "REFC"
                        else "the wrong variable or level"
                    )
                    raise RuntimeError(
                        f"Downloaded HRRR field is {detail} at the requested forecast time"
                    )
                if element == "TMP" and attributes.get("GRIB_UNIT") not in {"[C]", "C"}:
                    raise RuntimeError("HRRR temperature was not decoded in Celsius")
                if element in {"UGRD", "VGRD"} and attributes.get("GRIB_UNIT") not in {
                    "[m/s]",
                    "m/s",
                }:
                    raise RuntimeError("HRRR wind was not decoded in meters per second")
                temporary = raster.with_suffix(".tmp.tif")
                self._run(
                    [
                        "gdal_translate",
                        "-q",
                        "--config",
                        "GDAL_CACHEMAX",
                        "64",
                        "--config",
                        "GRIB_NORMALIZE_UNITS",
                        "YES",
                        "-of",
                        "GTiff",
                        "-ot",
                        "Float32",
                        "-b",
                        "1",
                        "-co",
                        "TILED=YES",
                        "-co",
                        "COMPRESS=DEFLATE",
                        str(field),
                        str(temporary),
                    ]
                )
                temporary.replace(raster)
                # Retain two model runs; native work and pruning share the lock.
                runs = sorted(
                    path
                    for path in self._root.iterdir()
                    if path.is_dir() and re.fullmatch(r"\d{10}", path.name)
                )
                for old in runs[:-2]:
                    if old.name != parsed.netloc:
                        shutil.rmtree(old)
            with TemporaryDirectory(prefix="tile-", dir=directory) as work:
                output = Path(work) / "tile.tif"
                self._run(
                    [
                        "gdalwarp",
                        "-q",
                        "--config",
                        "GDAL_CACHEMAX",
                        "64",
                        "-wm",
                        "64",
                        "-t_srs",
                        "EPSG:3857",
                        "-te",
                        *map(str, bounds),
                        "-ts",
                        "256",
                        "256",
                        "-r",
                        "near",
                        "-ot",
                        "Float32",
                        "-dstnodata",
                        "-9999",
                        "-of",
                        "GTiff",
                        str(raster),
                        str(output),
                    ]
                )
                return output.read_bytes()


def color_hrrr_reflectivity(
    data: bytes, color_table: tuple[tuple[int, tuple[int, int, int]], ...]
) -> bytes:
    """! @brief Convert raw numeric reflectivity into a transparent PNG.

    @param data Encoded 256-by-256 single-band reflectivity image, in dBZ.
    @param color_table Ordered pairs of dBZ reference values and RGB colors.
    @return RGBA PNG with transparent invalid pixels and pixels below 5 dBZ.
    @exception ValueError If the tile size or numeric mode is unsupported or the palette is empty.
    """
    with Image.open(BytesIO(data)) as image:
        if image.mode not in ("F", "I", "I;16", "I;16B", "I;16L"):
            raise ValueError("HRRR did not produce raw single-band reflectivity")
        if image.size != (256, 256):
            raise ValueError("HRRR produced an unexpected tile size")
        colors = []
        for value in cast(tuple[float, ...], image.get_flattened_data()):
            if not math.isfinite(value) or value < 5 or value > 95:
                colors.append((0, 0, 0, 0))
            else:
                _, rgb = min(color_table, key=lambda item: abs(item[0] - value))
                colors.append((*rgb, 255))
        result = Image.new("RGBA", image.size)
        result.putdata(colors)
        output = BytesIO()
        result.save(output, format="PNG")
        return output.getvalue()

# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""HRRR tile decoding, coverage, coloring, and cache regressions."""

import json
import pathlib
from io import BytesIO
from unittest.mock import Mock

import pytest

from weatherforge.providers.hrrr_radar import HrrrRadarProvider

Image = pytest.importorskip("PIL.Image")

from weatherforge.radar.hrrr_tile_renderer import HrrrTileRenderer  # noqa: E402
from weatherforge.radar.hrrr_tiles import (  # noqa: E402
    HrrrTileSource,
    color_hrrr_reflectivity,
    location_tile,
    reflectivity_summary,
    tile_bounds,
)
from weatherforge.radar.radar_palette import UNIVERSAL_DBZ, RadarPalette  # noqa: E402
from weatherforge.radar_provider_if import RadarFrame  # noqa: E402

NOW = 1790945700  # 2026-10-02 12:55 UTC
HOUR = NOW // 3600 * 3600
RUN = "2026100212"


def _index(run=RUN):
    return f"1:0:d={run}:REFC:entire atmosphere:1 hour fcst:\n2:500:d={run}:TMP:2 m above ground:1 hour fcst:\n"


def _response(index=None, status=200):
    response = Mock(status_code=status, text=_index() if index is None else index)
    return response


def _provider():
    session = Mock()
    session.get.return_value = _response()
    return HrrrRadarProvider(session=session, clock=lambda: NOW), session


def test_web_mercator_bounds() -> None:
    assert tile_bounds(1, 0, 0) == pytest.approx([-20037508.342789244, 0, 0, 20037508.342789244])
    with pytest.raises(ValueError):
        tile_bounds(4, 16, 1)


def _grib_message():
    data = bytearray(24)
    data[:4] = b"GRIB"
    data[7] = 2
    data[8:16] = len(data).to_bytes(8, "big")
    data[-4:] = b"7777"
    return bytes(data)


def _range_response(data=None, status=206, content_range="bytes 100-123/10000"):
    data = _grib_message() if data is None else data
    response = Mock(status_code=status, headers={"Content-Range": content_range})
    response.iter_content.return_value = iter([data])
    return response


def test_download_requires_a_valid_single_message_byte_range(tmp_path: pathlib.Path) -> None:
    session = Mock()
    session.get.return_value = _range_response()
    source = HrrrTileSource(tmp_path, session)
    assert source._download("https://example.test/field.grib2", 100, 123) == _grib_message()
    assert session.get.call_args.kwargs["headers"]["Range"] == "bytes=100-123"
    assert session.get.call_args.kwargs["stream"] is True


@pytest.mark.parametrize(
    ("status", "content_range", "data"),
    [
        (200, "", _grib_message()),
        (206, "bytes 0-23/10000", _grib_message()),
        (206, "bytes 100-123/10000", b"truncated"),
    ],
)
def test_full_file_wrong_range_and_truncated_download_are_rejected(
    tmp_path, status, content_range, data
):
    session = Mock()
    session.get.return_value = _range_response(data, status, content_range)
    with pytest.raises(RuntimeError):
        HrrrTileSource(tmp_path, session)._download("https://example.test/field.grib2", 100, 123)
    session.get.return_value.close.assert_called_once()


@pytest.mark.parametrize(
    "attributes",
    [
        {"GRIB_ELEMENT": "TMP", "GRIB_SHORT_NAME": "0-EATM", "GRIB_VALID_TIME": str(HOUR + 3600)},
        {"GRIB_ELEMENT": "REFC", "GRIB_SHORT_NAME": "0-SFC", "GRIB_VALID_TIME": str(HOUR + 3600)},
        {"GRIB_ELEMENT": "REFC", "GRIB_SHORT_NAME": "0-EATM", "GRIB_VALID_TIME": str(HOUR + 7200)},
    ],
)
def test_decoder_rejects_wrong_variable_surface_or_valid_time(tmp_path, attributes):
    provider, _ = _provider()
    source = HrrrTileSource(tmp_path, Mock())
    source._checked = True
    source._download = Mock(return_value=_grib_message())
    source._run = Mock(return_value=json.dumps({"bands": [{"metadata": {"": attributes}}]}))
    with pytest.raises(RuntimeError, match="not composite reflectivity"):
        source.tile(provider.get_frames()[0].tile_url, 4, 3, 6)
    source._run.assert_called_once()


def _tiff():
    image = Image.new("F", (256, 256), -9999)
    image.putpixel((0, 0), 20)
    image.putpixel((1, 0), 50)
    image.putpixel((2, 0), float("nan"))
    stream = BytesIO()
    image.save(stream, format="TIFF")
    return stream.getvalue()


def test_raw_reflectivity_becomes_transparent_clear_and_colored_precipitation() -> None:
    result = Image.open(BytesIO(color_hrrr_reflectivity(_tiff(), UNIVERSAL_DBZ)))
    assert result.getpixel((0, 0)) == (0, 163, 224, 255)
    assert result.getpixel((1, 0)) == (193, 0, 0, 255)
    assert result.getpixel((2, 0))[3] == 0
    assert result.getpixel((3, 0))[3] == 0


@pytest.mark.parametrize(
    ("value", "covered", "visible"),
    [
        (-10.0, 65536, 0),
        (-9999.0, 0, 0),
        (float("nan"), 0, 0),
        (20.0, 65536, 65536),
    ],
)
def test_summary_distinguishes_clear_weather_from_missing_coverage(value, covered, visible):
    stream = BytesIO()
    Image.new("F", (256, 256), value).save(stream, format="TIFF")
    result = reflectivity_summary(stream.getvalue())
    assert result["covered"] == covered
    assert result["visible"] == visible
    assert (result["max_dbz"] is None) == (covered == 0)


def test_diagnostic_location_uses_correct_tile() -> None:
    assert location_tile(42.8, -83.0) == (7, 34, 47)
    with pytest.raises(ValueError):
        location_tile(float("nan"), -83.0)


def test_colorized_output_is_not_misread_as_dbz() -> None:
    stream = BytesIO()
    Image.new("RGB", (256, 256)).save(stream, format="TIFF")
    with pytest.raises(ValueError, match="raw single-band"):
        color_hrrr_reflectivity(stream.getvalue(), UNIVERSAL_DBZ)


def test_hrrr_tiles_flow_through_local_cache_and_classic_palette(tmp_path: pathlib.Path) -> None:
    provider, _ = _provider()
    source = Mock()
    source.tile.return_value = _tiff()
    renderer = HrrrTileRenderer(tmp_path, source)
    frame = provider.get_frames()[0]
    universal = renderer.render(frame, 4, 3, 6)
    classic = renderer.render(frame, 4, 3, 6, RadarPalette.CLASSIC)
    assert renderer.render(frame, 4, 3, 6, RadarPalette.CLASSIC) == classic
    assert Image.open(BytesIO(universal)).getpixel((0, 0)) == (0, 163, 224, 255)
    assert Image.open(BytesIO(classic)).getpixel((0, 0)) == (0, 200, 0, 255)
    source.tile.assert_called_once()


def test_same_timestamp_from_different_sources_has_separate_tiles(tmp_path: pathlib.Path) -> None:
    provider, _ = _provider()
    frame = provider.get_frames()[0]
    other = RadarFrame(frame.timestamp, frame.tile_url.replace("end=499", "end=500"), 9)
    source = Mock()
    source.tile.return_value = _tiff()
    renderer = HrrrTileRenderer(tmp_path, source)
    renderer.render(frame, 4, 3, 6)
    renderer.render(other, 4, 3, 6)
    assert source.tile.call_count == 2

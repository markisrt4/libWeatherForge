# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""PNG caching and failure recovery cases adapted from OpenRoadCode."""

from io import BytesIO
from unittest.mock import Mock

import pytest

from weatherforge.radar_provider_if import RadarFrame

Image = pytest.importorskip("PIL.Image")

from weatherforge.radar.radar_palette import RadarPalette  # noqa: E402
from weatherforge.radar.rainviewer_tiles import RainViewerTileSource  # noqa: E402

FRAME = RadarFrame(200, "https://example.test/200/{z}/{x}/{y}.png", max_zoom=7)


def _png(pixel=(0, 163, 224, 255)) -> bytes:
    with BytesIO() as output:
        Image.new("RGBA", (256, 256), pixel).save(output, format="PNG")
        return output.getvalue()


def test_source_png_is_shared_across_palettes(tmp_path):
    original = _png()
    session = Mock()
    session.get.return_value.content = original
    source = RainViewerTileSource(tmp_path, session=session)
    assert source.render(FRAME, 7, 34, 47) == original
    classic = source.render(FRAME, 7, 34, 47, RadarPalette.CLASSIC)
    with Image.open(BytesIO(classic)) as image:
        assert image.getpixel((0, 0)) == (0, 200, 0, 255)
    session.get.assert_called_once_with("https://example.test/200/7/34/47.png", timeout=10)
    session.get.return_value.close.assert_called_once()


def test_blank_png_remains_available_and_failed_fetch_can_be_retried(tmp_path):
    blank = _png((0, 0, 0, 0))
    session = Mock()
    session.get.return_value.content = blank
    source = RainViewerTileSource(tmp_path, session=session)
    assert source.render(FRAME, 1, 0, 0) == blank
    session.get.return_value.content = b"<html>bad upstream</html>"
    with pytest.raises(OSError):
        source.render(FRAME, 1, 1, 0)
    assert len(list(tmp_path.rglob("*.png"))) == 1
    session.get.return_value.content = blank
    assert source.render(FRAME, 1, 1, 0) == blank


def test_corrupt_disk_cache_recovers(tmp_path):
    session = Mock()
    session.get.return_value.content = _png()
    source = RainViewerTileSource(tmp_path, session=session)
    expected = source.render(FRAME, 1, 0, 0)
    (cached_tile,) = tmp_path.rglob("*.png")
    cached_tile.write_bytes(b"broken cache")
    assert source.render(FRAME, 1, 0, 0) == expected
    assert cached_tile.read_bytes() == expected
    assert session.get.call_count == 2

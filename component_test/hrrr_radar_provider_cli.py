# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Probe live NOAA HRRR frame discovery and optionally render a tile."""

import argparse
from datetime import UTC, datetime
from pathlib import Path

import requests

from weatherforge.providers.hrrr_radar import HrrrRadarProvider


def main() -> None:
    """Show upcoming forecasts and the selected model field."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--frame",
        type=int,
        choices=range(1, 7),
        default=1,
        help="Which upcoming hourly frame to check (1–6)",
    )
    parser.add_argument("--output", type=Path, help="Render the selected tile to a PNG")
    parser.add_argument("--verify-cache", action="store_true")
    parser.add_argument(
        "--location", nargs=2, type=float, metavar=("LATITUDE", "LONGITUDE")
    )
    parser.add_argument(
        "--cache", type=Path, default=Path.home() / ".cache" / "weatherforge" / "hrrr"
    )
    args = parser.parse_args()
    if args.verify_cache and args.output is None:
        parser.error("--verify-cache requires --output")
    provider = HrrrRadarProvider()
    try:
        frames = provider.get_frames()
    finally:
        provider.close()
    for frame in frames:
        print(
            f"Forecast valid UTC: {datetime.fromtimestamp(frame.timestamp, UTC).isoformat()}"
        )
    frame = frames[args.frame - 1]
    print(f"Selected model field: {frame.tile_url.split('?')[0]}")
    if args.output is None:
        return

    from weatherforge.radar.hrrr_tiles import (
        HrrrTileSource,
        color_hrrr_reflectivity,
        location_tile,
        reflectivity_summary,
    )
    from weatherforge.radar.radar_palette import UNIVERSAL_DBZ

    tile = location_tile(*args.location) if args.location else (4, 3, 6)
    with requests.Session() as session:
        numeric = HrrrTileSource(args.cache, session).tile(frame.tile_url, *tile)
    summary = reflectivity_summary(numeric)
    if not summary["covered"]:
        parser.exit(1, "This tile has no usable model coverage.\n")
    print(f"Model coverage: {summary['covered'] / summary['total']:.1%} of tile pixels")
    print(f"Visible reflectivity: {summary['visible'] / summary['covered']:.1%} of covered pixels")
    print(f"Maximum reflectivity: {summary['max_dbz']} dBZ")
    png = color_hrrr_reflectivity(numeric, UNIVERSAL_DBZ)
    if args.verify_cache:
        from unittest.mock import Mock

        from weatherforge.radar.hrrr_tile_renderer import HrrrTileRenderer

        cache = args.cache / "png"
        source = Mock()
        source.tile.return_value = numeric
        png = HrrrTileRenderer(cache, source).render(frame, *tile)
        offline = Mock()
        offline.tile.side_effect = RuntimeError("Cached PNG should not require a model tile")
        if HrrrTileRenderer(cache, offline).render(frame, *tile) != png:
            parser.exit(1, "Cached reflectivity PNG differs from the rendered tile.\n")
        print("Reflectivity PNG cache verified")
    args.output.write_bytes(png)
    print(f"Saved {args.output}")


if __name__ == "__main__":
    main()

# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Live RainViewer radar-provider component test."""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
from pathlib import Path

from weatherforge.providers.rainviewer_radar import RainViewerRadarProvider


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tile", nargs=3, type=int, metavar=("Z", "X", "Y"))
    parser.add_argument("--palette", choices=("universal", "classic"), default="universal")
    parser.add_argument("--output", type=Path, default=Path("rainviewer.png"))
    parser.add_argument("--verify-cache", action="store_true")
    parser.add_argument(
        "--cache", type=Path, default=Path.home() / ".cache" / "weatherforge" / "rainviewer"
    )
    args = parser.parse_args()
    if args.verify_cache and args.tile is None:
        parser.error("--verify-cache requires --tile")
    provider = RainViewerRadarProvider()
    try:
        frames = provider.get_frames()
    finally:
        provider.close()
    latest = frames[-1]

    print("libWeatherForge Radar Provider Component Test")
    print("Provider: rainviewer")
    print(f"Frames: {len(frames)}")
    print(f"Latest: {datetime.fromtimestamp(latest.timestamp, tz=UTC).isoformat()}")
    print(f"Tile template: {latest.tile_url}")

    if "{z}" not in latest.tile_url or "{x}" not in latest.tile_url or "{y}" not in latest.tile_url:
        raise RuntimeError("Provider returned a non-XYZ radar tile template")
    if args.tile is not None:
        from weatherforge.radar.radar_palette import RadarPalette
        from weatherforge.radar.rainviewer_tiles import RainViewerTileSource

        source = RainViewerTileSource(args.cache)
        try:
            z, x, y = args.tile
            data = source.render(latest, z, x, y, RadarPalette(args.palette))
        finally:
            source.close()
        if args.verify_cache:
            from unittest.mock import Mock

            offline = Mock()
            offline.get.side_effect = RuntimeError("Cached PNG should not require a download")
            cached = RainViewerTileSource(args.cache, session=offline)
            if cached.render(latest, z, x, y, RadarPalette(args.palette)) != data:
                parser.exit(1, "Cached RainViewer PNG differs from the downloaded tile.\n")
            print("RainViewer PNG cache verified")
        args.output.write_bytes(data)
        print(f"Saved {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

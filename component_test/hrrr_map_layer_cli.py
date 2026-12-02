# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Probe a real HRRR model heatmap using the library's tile renderer."""

import argparse
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path

import requests
from PIL import Image

from weatherforge.providers.hrrr_map_layer import HrrrMapLayerProvider
from weatherforge.radar.hrrr_map_layers import render_model_layer
from weatherforge.radar.hrrr_tiles import HrrrTileSource, location_tile


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kind", choices=("temperature", "wind"), required=True)
    parser.add_argument("--location", nargs=2, type=float, required=True, metavar=("LAT", "LON"))
    parser.add_argument("--output", type=Path)
    parser.add_argument("--cache", type=Path, default=Path.home() / ".cache/weatherforge/hrrr")
    args = parser.parse_args()
    provider = HrrrMapLayerProvider()
    try:
        frame = provider.get_frame(args.kind)
        z, x, y = location_tile(*args.location)
        with requests.Session() as session:
            source = HrrrTileSource(args.cache, session)
            png = render_model_layer(frame, source, z, x, y)
        with Image.open(BytesIO(png)) as image:
            image = image.convert("RGBA")
            covered = sum(image.getchannel("A").histogram()[1:])
            print(f"Model coverage: {covered / (image.width * image.height):.1%} of tile pixels")
            if not covered:
                raise RuntimeError("This tile has no usable model coverage")
        output = args.output or Path.home() / f".cache/weatherforge/hrrr-{args.kind}.png"
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(png)
        print("Layer:", args.kind)
        print("Forecast valid UTC:", datetime.fromtimestamp(frame.timestamp, UTC).isoformat())
        print(f"Diagnostic tile: {z}/{x}/{y}")
        print("Saved:", output)
    except (OSError, RuntimeError, ValueError) as error:
        parser.exit(1, f"HRRR map layer probe failed: {error}\n")
    finally:
        provider.close()


if __name__ == "__main__":
    main()

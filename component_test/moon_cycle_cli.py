"""Probe lunar cycles and optional observer-relative Moon position offline."""

import argparse
from datetime import datetime

from weatherforge.moon import moon_cycle, moon_position


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--at", help="ISO 8601 timestamp with UTC offset, default now")
    parser.add_argument("--location", type=float, nargs=2, metavar=("LAT", "LON"))
    parser.add_argument("--altitude-m", type=float, default=0.0)
    parser.add_argument("--refraction", action="store_true")
    args = parser.parse_args()
    try:
        at = datetime.fromisoformat(args.at) if args.at is not None else None
        cycle = moon_cycle(at)
        position = None
        if args.location is not None:
            latitude, longitude = args.location
            position = moon_position(
                latitude,
                longitude,
                cycle.at,
                altitude_m=args.altitude_m,
                refraction=args.refraction,
            )
    except ValueError as error:
        parser.error(str(error))

    print(f"{cycle.at.isoformat()}  {cycle.phase.value}")
    print(f"Illuminated: {cycle.illuminated_fraction:.1%}")
    print("Waxing" if cycle.waxing else "Waning")
    if position is not None:
        print(f"Azimuth: {position.azimuth_deg:.2f}° clockwise from true north")
        print(f"Elevation: {position.elevation_deg:.2f}° (refraction: {position.refraction})")
        direction = position.direction_enu
        print(f"ENU: {direction.east:.6f}, {direction.north:.6f}, {direction.up:.6f}")
    for event in cycle.upcoming:
        print(f"{event.at.isoformat()}  {event.phase.value}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

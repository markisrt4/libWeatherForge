"""Probe lunar cycles and optional observer-relative Moon position offline."""

import argparse
from datetime import datetime

from weatherforge.moon import moon_cycle, moon_position, moon_track


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--at", help="ISO 8601 timestamp with UTC offset, default now")
    parser.add_argument("--location", type=float, nargs=2, metavar=("LAT", "LON"))
    parser.add_argument("--altitude-m", type=float, default=0.0)
    parser.add_argument("--refraction", action="store_true")
    parser.add_argument("--track", action="store_true", help="Print a series of pointing samples")
    parser.add_argument("--duration-seconds", type=int, default=3600)
    parser.add_argument("--step-seconds", type=int, default=300)
    args = parser.parse_args()
    if args.track and args.location is None:
        parser.error("--track requires --location")
    try:
        at = datetime.fromisoformat(args.at) if args.at is not None else None
        if args.track:
            samples = moon_track(
                *args.location,
                at,
                duration_seconds=args.duration_seconds,
                step_seconds=args.step_seconds,
                altitude_m=args.altitude_m,
                refraction=args.refraction,
            )
            for sample in samples:
                print(
                    f"{sample.at.isoformat()}  az {sample.azimuth_deg:6.2f}°  "
                    f"el {sample.elevation_deg:6.2f}°"
                )
            return 0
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

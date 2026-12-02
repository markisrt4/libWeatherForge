"""Probe moon phase, illumination, and upcoming quarters offline."""

import argparse
from datetime import datetime

from weatherforge.moon import moon_cycle


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--at", help="ISO 8601 timestamp with UTC offset, default now")
    args = parser.parse_args()
    try:
        at = datetime.fromisoformat(args.at) if args.at is not None else None
        cycle = moon_cycle(at)
    except ValueError as error:
        parser.error(str(error))

    print(f"{cycle.at.isoformat()}  {cycle.phase.value}")
    print(f"Illuminated: {cycle.illuminated_fraction:.1%}")
    print("Waxing" if cycle.waxing else "Waning")
    for event in cycle.upcoming:
        print(f"{event.at.isoformat()}  {event.phase.value}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

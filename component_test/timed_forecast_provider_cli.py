# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Probe a live hourly forecast at a coordinate and requested time."""

import argparse
from datetime import UTC, datetime, timedelta

import requests
from _measurements import measurement

from weatherforge.models import TimedLocation
from weatherforge.timed_forecast import TimedForecastProvider


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--location", nargs=2, type=float, required=True, metavar=("LAT", "LON"))
    parser.add_argument(
        "--hours", type=float, default=1, help="Forecast offset in hours (default: 1)"
    )
    args = parser.parse_args()
    if not 0 <= args.hours <= 144:
        parser.error("--hours must be between 0 and 144")
    provider = TimedForecastProvider()
    try:
        requested_at = datetime.now(UTC) + timedelta(hours=args.hours)
        (forecast,) = provider.forecast((TimedLocation(*args.location, requested_at),))
    except (requests.RequestException, ValueError) as error:
        parser.exit(1, f"Timed forecast probe failed: {error}\n")
    finally:
        provider.close()
    print("Requested time UTC:", requested_at.isoformat(timespec="minutes"))
    print("Forecast time UTC:", forecast.valid_at.isoformat(timespec="minutes"))
    print("Condition:", forecast.condition.value)
    for label, value, unit in (
        ("Temperature", forecast.temperature_c, "°C"),
        ("Precipitation chance", forecast.rain_probability_percent, "%"),
        ("Wind", forecast.wind_kmh, "km/h"),
    ):
        measurement(label, value, unit)


if __name__ == "__main__":
    main()

# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Live Open-Meteo provider component test."""

from __future__ import annotations

import argparse
from pathlib import Path

from _measurements import measurement

from weatherforge.forecast_cache import ForecastCache
from weatherforge.models import WeatherLocation
from weatherforge.providers.open_meteo import OpenMeteoWeatherProvider


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch live weather through WeatherProviderIf")
    parser.add_argument("--latitude", type=float, required=True)
    parser.add_argument("--longitude", type=float, required=True)
    parser.add_argument("--name", default="Component test location")
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    if args.offline and args.cache is None:
        parser.error("--offline requires --cache")

    provider = OpenMeteoWeatherProvider()
    location = WeatherLocation(args.latitude, args.longitude, args.name, "component-test")
    try:
        if args.cache is None:
            state = provider.refresh(location)
        else:
            result = ForecastCache(provider, args.cache).get(location, 600, offline=args.offline)
            state = result.state
            print(f"Cached: {result.from_cache}; stale: {result.stale}")
    finally:
        provider.close()

    print("libWeatherForge Weather Provider Component Test")
    print(f"Provider: {state.source.display_name} ({state.source.provider_id})")
    print(f"Location: {state.location_name}")
    print(f"Position: {state.latitude:.5f}, {state.longitude:.5f}")
    measurement("Temperature", state.current.temperature_k, "K")
    measurement("Feels like", state.current.apparent_temperature_k, "K")
    print(f"Humidity: {state.current.relative_humidity}")
    print(f"Condition: {state.current.condition.value}")
    measurement("Wind", state.current.wind_speed_m_s, "m/s")
    print(f"Hourly forecasts: {len(state.hourly)}")
    print(f"Daily forecasts: {len(state.daily)}")

    if not state.hourly or not state.daily:
        raise RuntimeError("Provider returned incomplete weather state")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

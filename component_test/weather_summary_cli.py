"""Show current conditions, today's forecast, alerts, and the lunar phase."""

import argparse
from contextlib import closing
from pathlib import Path

import requests

from _measurements import measurement

from weatherforge.forecast_cache import ForecastCache
from weatherforge.models import WeatherLocation
from weatherforge.providers.nws_weather_alert import NwsWeatherAlertProvider
from weatherforge.providers.open_meteo import OpenMeteoWeatherProvider


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--latitude", type=float, required=True)
    parser.add_argument("--longitude", type=float, required=True)
    parser.add_argument("--cache", type=Path, required=True)
    args = parser.parse_args()
    if not (-90 <= args.latitude <= 90 and -180 <= args.longitude <= 180):
        parser.error("Coordinates are out of range")
    location = WeatherLocation(args.latitude, args.longitude, "Selected location", "component-test")

    available = False
    try:
        with closing(OpenMeteoWeatherProvider()) as provider:
            result = ForecastCache(provider, args.cache).get(location, 600)
    except (requests.RequestException, OSError, RuntimeError, ValueError) as error:
        print(f"Open-Meteo forecast unavailable: {type(error).__name__}")
    else:
        available = True
        state = result.state
        print(f"Current conditions: {state.current.condition.value.replace('_', ' ')}")
        print(f"Forecast source: {state.source.display_name}")
        if result.stale:
            print("Showing a stale cached forecast.")
        measurement("Temperature", state.current.temperature_k, "K")
        measurement("Feels like", state.current.apparent_temperature_k, "K")
        measurement("Wind", state.current.wind_speed_m_s, "m/s")
        if state.current.relative_humidity is not None:
            measurement("Humidity", state.current.relative_humidity * 100, "%")
        if state.daily:
            today = state.daily[0]
            print(f"Daily outlook: {today.date}")
            measurement("High", today.temperature_high_k, "K")
            measurement("Low", today.temperature_low_k, "K")
            if today.precipitation_probability is not None:
                measurement("Precipitation chance", today.precipitation_probability * 100, "%")

    try:
        with closing(NwsWeatherAlertProvider()) as provider:
            alerts = provider.active_alerts(location)
    except (requests.RequestException, ValueError) as error:
        print(f"NWS alerts unavailable: {type(error).__name__}")
    else:
        print(f"NWS active alerts: {len(alerts)}")
        for alert in alerts[:3]:
            print(f"  {alert.headline}")

    try:
        from weatherforge.moon import moon_cycle
    except ModuleNotFoundError as error:
        if error.name != "astronomy":
            raise
        print("Moon phase unavailable. Install the moon extra.")
    else:
        cycle = moon_cycle()
        print(f"Moon: {cycle.phase.value.replace('_', ' ')} ({cycle.illuminated_fraction:.0%} lit)")
    return int(not available)


if __name__ == "__main__":
    raise SystemExit(main())

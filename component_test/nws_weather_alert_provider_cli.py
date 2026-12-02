"""Probe live NWS alerts for coordinates in the United States."""

import argparse

from weatherforge.models import WeatherLocation
from weatherforge.providers.nws_weather_alert import NwsWeatherAlertProvider


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--latitude", type=float, required=True)
    parser.add_argument("--longitude", type=float, required=True)
    parser.add_argument("--user-agent", default=NwsWeatherAlertProvider.USER_AGENT)
    args = parser.parse_args()
    provider = NwsWeatherAlertProvider(user_agent=args.user_agent)
    location = WeatherLocation(args.latitude, args.longitude, "Probe location", "component-test")
    try:
        alerts = provider.active_alerts(location)
    finally:
        provider.close()
    print(f"NWS returned {len(alerts)} active alerts")
    for alert in alerts:
        print(f"{alert.severity.value}: {alert.headline} ({alert.effective_at.isoformat()})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

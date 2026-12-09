# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Hourly forecasts selected by coordinates and time."""

import math
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import cast

import requests

from weatherforge.models import TimedForecast, TimedLocation
from weatherforge.providers.open_meteo import OpenMeteoWeatherProvider
from weatherforge.timed_forecast_provider_if import TimedForecastProviderIf

__all__ = ["TimedForecast", "TimedForecastProvider", "TimedLocation"]


class TimedForecastProvider(TimedForecastProviderIf):
    """! @brief Fetch hourly Open-Meteo forecasts for a batch of location and time pairs."""

    def __init__(self, session: requests.Session | None = None) -> None:
        """! @brief Configure batched Open-Meteo queries for explicit points and times.

        @param self Timed forecast adapter.
        @param session Optional caller-owned HTTP session. A new session is owned by the provider.
        """
        self._owns_session = session is None
        self._session = session if session is not None else requests.Session()

    def close(self) -> None:
        """! @brief Close the HTTP connection pool owned by the provider.

        @param self Timed forecast adapter.
        """
        if self._owns_session:
            self._session.close()

    def forecast(self, locations: tuple[TimedLocation, ...]) -> tuple[TimedForecast, ...]:
        """! @brief Return forecasts in input order using the nearest hour within one hour.

        @param self Timed forecast adapter.
        @param locations Geographic points in decimal degrees with offset-aware requested times.
        @return One forecast per input, with the selected valid time in UTC.
        @exception ValueError If an input has no nearby forecast or required provider data is
            invalid.
        @exception requests.RequestException If the Open-Meteo request fails.
        """
        results = []
        for result in self.forecast_available(locations):
            if result is None:
                raise ValueError("Requested time is outside the available hourly forecast")
            results.append(result)
        return tuple(results)

    def forecast_available(
        self, locations: tuple[TimedLocation, ...]
    ) -> tuple[TimedForecast | None, ...]:
        """! @brief Return one result per input, using None for times outside coverage.

        Uses the nearest available model hour, including hours exactly one hour away.
        Out-of-range measurements are represented by None in their forecast.

        @param self Timed forecast adapter.
        @param locations Geographic points in decimal degrees with offset-aware requested times.
        @return Results with UTC valid times in input order, with None for times outside coverage.
        @exception ValueError If the provider returns the wrong location count or has no hourly
            times.
        @exception requests.RequestException If the Open-Meteo request fails.
        """
        if not locations:
            return ()
        params: dict[str, str | int] = {
            "latitude": ",".join(str(location.latitude) for location in locations),
            "longitude": ",".join(str(location.longitude) for location in locations),
            "hourly": "temperature_2m,precipitation_probability,wind_speed_10m,weather_code",
            "timezone": "UTC",
            "timeformat": "unixtime",
            "forecast_days": 7,
            "temperature_unit": "celsius",
            "wind_speed_unit": "kmh",
        }
        response = self._session.get(OpenMeteoWeatherProvider.URL, params=params, timeout=15)
        response.raise_for_status()
        payload = response.json()
        forecasts = payload if isinstance(payload, list) else [payload]
        if len(forecasts) != len(locations):
            raise ValueError("Timed forecast returned an unexpected number of locations")
        results: list[TimedForecast | None] = []
        for location, forecast in zip(locations, forecasts, strict=True):
            hourly: Mapping[str, Sequence[object]] = forecast.get("hourly", {})
            times = cast(Sequence[float], hourly.get("time", ()))
            if not times:
                raise ValueError("Timed forecast has no hourly data")
            requested_at = location.time.timestamp()
            index = min(range(len(times)), key=lambda i: abs(times[i] - requested_at))
            if abs(times[index] - requested_at) > 3600:
                results.append(None)
                continue

            def value(
                key: str,
                low: float,
                high: float,
                hourly: Mapping[str, Sequence[object]] = hourly,
                index: int = index,
            ) -> float | None:
                values = hourly.get(key, ())
                item = values[index] if index < len(values) else None
                return (
                    item
                    if isinstance(item, (float, int))
                    and not isinstance(item, bool)
                    and math.isfinite(item)
                    and low <= item <= high
                    else None
                )

            code = value("weather_code", 0, 99)
            weather_code = int(code) if code is not None and code == int(code) else None
            results.append(
                TimedForecast(
                    location,
                    datetime.fromtimestamp(times[index], UTC),
                    value("temperature_2m", -100, 70),
                    value("precipitation_probability", 0, 100),
                    value("wind_speed_10m", 0, 500),
                    OpenMeteoWeatherProvider._condition(weather_code),
                )
            )
        return tuple(results)

# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Hourly city weather for a city weather map, using UTC throughout."""

import math
from collections.abc import Mapping, Sequence
from itertools import pairwise
from typing import cast

import requests

from weatherforge.city_weather_provider_if import CityWeatherProviderIf
from weatherforge.models import CityWeatherHours, WeatherCity
from weatherforge.providers.open_meteo import OpenMeteoWeatherProvider

__all__ = ["CityWeatherHours", "CityWeatherProvider", "WeatherCity", "city_value"]


def city_value(
    weather: CityWeatherHours, kind: str, hours: int, period: str, anchor: int
) -> float | None:
    """! @brief Select an hourly snapshot or a complete rainfall total over 1–24 hours.

    Precipitation at time T is the amount in the preceding hour. Any missing
    hour makes a total unavailable, rather than quietly becoming zero rain.

    @param weather Hourly UTC series for one named city.
    @param kind Measurement to select, either temperature, wind, or precipitation.
    @param hours Integer hour offset or accumulation length in the inclusive range 1–24.
    @param period Direction relative to the anchor, either past or future.
    @param anchor Reference hour as UTC Unix seconds.
    @return Celsius, km/h, or millimeters as selected, or None if data is missing.
    @exception ValueError If the view, direction, or number of hours is invalid.
    """
    if kind not in {"temperature", "wind", "precipitation"} or period not in {"past", "future"}:
        raise ValueError("Unknown city weather view")
    if not isinstance(hours, int) or isinstance(hours, bool) or not 1 <= hours <= 24:
        raise ValueError("City weather hours must be between 1 and 24")
    lookup = {time: index for index, time in enumerate(weather.times)}
    if kind == "precipitation":
        end = anchor if period == "past" else anchor + hours * 3600
        selected = range(end - (hours - 1) * 3600, end + 1, 3600)
        values = [weather.precipitation_mm[lookup[t]] if t in lookup else None for t in selected]
        if None in values:
            return None
        return sum(value for value in values if value is not None)
    target = anchor + hours * 3600 * (-1 if period == "past" else 1)
    index = lookup.get(target)
    if index is None:
        return None
    return (weather.temperature_c if kind == "temperature" else weather.wind_kmh)[index]


class CityWeatherProvider(CityWeatherProviderIf):
    """! @brief Fetch recent model estimates and future hourly forecasts in one batch."""

    def __init__(self, session: requests.Session | None = None) -> None:
        """! @brief Set up an Open-Meteo city forecast adapter.

        @param self City forecast adapter.
        @param session Optional caller-owned HTTP session. A new session is owned by the provider.
        """
        self._owns_session = session is None
        self._session = session if session is not None else requests.Session()

    def close(self) -> None:
        """! @brief Close the HTTP connection pool owned by the provider.

        @param self City forecast adapter.
        """
        if self._owns_session:
            self._session.close()

    def hourly(self, cities: tuple[WeatherCity, ...]) -> tuple[CityWeatherHours, ...]:
        """! @brief Return matching Celsius/km/h/mm time series for up to twelve map cities.

        @param self City forecast adapter.
        @param cities Named locations in decimal degrees north and east, in requested order.
        @return One series per city in input order, using UTC Unix seconds and None for gaps.
        @exception ValueError If cities, response counts, timestamps, or units are invalid.
        @exception requests.RequestException If the Open-Meteo request fails.
        """
        if not cities:
            return ()
        if len(cities) > 12 or any(
            not city.name
            or not math.isfinite(city.latitude)
            or not math.isfinite(city.longitude)
            or not -90 <= city.latitude <= 90
            or not -180 <= city.longitude <= 180
            for city in cities
        ):
            raise ValueError("City weather requires up to twelve valid named locations")
        params: dict[str, str | int] = {
            "latitude": ",".join(str(city.latitude) for city in cities),
            "longitude": ",".join(str(city.longitude) for city in cities),
            "hourly": "temperature_2m,wind_speed_10m,precipitation",
            "past_days": 2,
            "forecast_days": 3,
            "timezone": "UTC",
            "timeformat": "unixtime",
            "temperature_unit": "celsius",
            "wind_speed_unit": "kmh",
            "precipitation_unit": "mm",
        }
        response = self._session.get(OpenMeteoWeatherProvider.URL, params=params, timeout=20)
        response.raise_for_status()
        payload = response.json()
        locations = payload if isinstance(payload, list) else [payload]
        if len(locations) != len(cities):
            raise ValueError("City weather returned an unexpected number of locations")
        results = []
        for city, location in zip(cities, locations, strict=True):
            hourly: Mapping[str, Sequence[object]] = location.get("hourly", {})
            times = cast(Sequence[int], hourly.get("time", ()))
            if (
                not times
                or any(not isinstance(t, int) or isinstance(t, bool) for t in times)
                or any(b <= a for a, b in pairwise(times))
            ):
                raise ValueError("City weather has no usable ordered hourly timestamps")
            units = location.get("hourly_units", {})
            for key, unit in (
                ("temperature_2m", "°C"),
                ("wind_speed_10m", "km/h"),
                ("precipitation", "mm"),
            ):
                if units.get(key) != unit:
                    raise ValueError(f"City weather returned unexpected {key} units")

            def values(
                key: str,
                low: float,
                high: float,
                hourly: Mapping[str, Sequence[object]] = hourly,
                count: int = len(times),
            ) -> tuple[float | None, ...]:
                raw = hourly.get(key, ())
                return tuple(
                    item
                    if isinstance(item, (int, float))
                    and not isinstance(item, bool)
                    and math.isfinite(item)
                    and low <= item <= high
                    else None
                    for item in (raw[i] if i < len(raw) else None for i in range(count))
                )

            results.append(
                CityWeatherHours(
                    city,
                    tuple(times),
                    values("temperature_2m", -100, 70),
                    values("wind_speed_10m", 0, 500),
                    values("precipitation", 0, 1000),
                )
            )
        return tuple(results)

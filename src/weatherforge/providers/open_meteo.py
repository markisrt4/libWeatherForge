# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Open-Meteo implementation of the weather provider contract."""

from __future__ import annotations

import time
from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import requests

from weatherforge._units import (
    celsius_to_kelvin,
    centimeters_to_meters,
    hectopascals_to_pascals,
    kilometers_per_hour_to_meters_per_second,
    millimeters_to_meters,
    percent_to_ratio,
)
from weatherforge.models import (
    CurrentWeather,
    DailyForecast,
    HourlyForecast,
    WeatherCondition,
    WeatherLocation,
    WeatherSource,
    WeatherState,
)
from weatherforge.weather_provider_if import WeatherProviderIf


class OpenMeteoWeatherProvider(WeatherProviderIf):
    """! @brief Normalize Open-Meteo point forecasts into the shared weather models."""

    URL = "https://api.open-meteo.com/v1/forecast"

    def __init__(
        self,
        *,
        timeout_seconds: float = 10.0,
        session: requests.Session | None = None,
        clock: Callable[[], float] = time.time,
        utc_timestamps: bool = False,
    ) -> None:
        """! @brief Configure Open-Meteo point requests and timestamp normalization.

        @param self Open-Meteo point forecast adapter.
        @param timeout_seconds Requests timeout for a forecast query, in seconds.
        @param session Optional caller-owned HTTP session. A new session is owned by the provider.
        @param clock Callable returning Unix seconds to stamp a successful fetch.
        @param utc_timestamps Convert the provider's local forecast times to offset-aware UTC when
            enabled.
        """
        self._timeout_seconds = timeout_seconds
        self._owns_session = session is None
        self._session = session if session is not None else requests.Session()
        self._clock = clock
        self._utc_timestamps = utc_timestamps

    def close(self) -> None:
        """! @brief Close the HTTP session created by this provider.

        @param self Open-Meteo point forecast adapter.
        """
        if self._owns_session:
            self._session.close()

    @property
    def provider_id(self) -> str:
        """! @brief Identify the Open-Meteo point forecast adapter.

        @param self Open-Meteo point forecast adapter.
        @return Stable provider key open_meteo.
        """
        return "open_meteo"

    def refresh(self, location: WeatherLocation | None = None) -> WeatherState:
        """! @brief Fetch and normalize current conditions, hourly forecasts, and daily forecasts.

        Temperatures, speeds, depths, and pressures are converted to SI units.
        With UTC timestamp conversion disabled, forecast times stay local as supplied.

        @param self Open-Meteo point forecast adapter.
        @param location Point to query in decimal degrees north and east, with caller-supplied
            location labels.
        @return Normalized weather with the fetch time in Unix seconds.
        @exception ValueError If a location is missing, the response is incomplete, or required time
            data is invalid.
        @exception requests.RequestException If the Open-Meteo request fails.
        """
        if location is None:
            raise ValueError("Open-Meteo requires a weather location")
        response = self._session.get(
            self.URL,
            params=self._request_params(location),
            timeout=self._timeout_seconds,
        )
        response.raise_for_status()
        forecast = response.json()
        if not isinstance(forecast, dict) or not all(
            key in forecast for key in ("current", "hourly", "daily")
        ):
            raise ValueError("Open-Meteo returned incomplete forecast data")
        zone = None
        if self._utc_timestamps:
            try:
                zone = ZoneInfo(forecast["timezone"])
            except (KeyError, TypeError, ZoneInfoNotFoundError) as error:
                raise ValueError("Open-Meteo returned no usable forecast time zone") from error
        return WeatherState(
            latitude=location.latitude,
            longitude=location.longitude,
            location_name=location.name,
            location_source=location.source,
            source=WeatherSource("open_meteo", "Open-Meteo"),
            fetched_at=self._clock(),
            current=self._current_weather(forecast["current"]),
            hourly=self._hourly_forecast(forecast["hourly"], zone),
            daily=self._daily_forecast(forecast["daily"], zone),
        )

    @staticmethod
    def _condition(code: int | None) -> WeatherCondition:
        if code == 0:
            return WeatherCondition.CLEAR
        if code in (1, 2):
            return WeatherCondition.PARTLY_CLOUDY
        if code == 3:
            return WeatherCondition.CLOUDY
        if code in (45, 48):
            return WeatherCondition.FOG
        if code in (51, 53, 55, 56, 57):
            return WeatherCondition.DRIZZLE
        if code in (61, 63, 65, 80, 81, 82):
            return WeatherCondition.RAIN
        if code in (66, 67):
            return WeatherCondition.FREEZING_RAIN
        if code in (71, 73, 75, 77, 85, 86):
            return WeatherCondition.SNOW
        if code in (95, 96, 99):
            return WeatherCondition.THUNDERSTORM
        return WeatherCondition.UNKNOWN

    @classmethod
    def _current_weather(cls, data: dict[str, Any]) -> CurrentWeather:
        return CurrentWeather(
            temperature_k=celsius_to_kelvin(data.get("temperature_2m")),
            apparent_temperature_k=celsius_to_kelvin(data.get("apparent_temperature")),
            relative_humidity=percent_to_ratio(data.get("relative_humidity_2m")),
            condition=cls._condition(data.get("weather_code")),
            precipitation_m=millimeters_to_meters(data.get("precipitation")),
            rain_m=millimeters_to_meters(data.get("rain")),
            showers_m=millimeters_to_meters(data.get("showers")),
            snowfall_m=centimeters_to_meters(data.get("snowfall")),
            cloud_cover=percent_to_ratio(data.get("cloud_cover")),
            pressure_msl_pa=hectopascals_to_pascals(data.get("pressure_msl")),
            surface_pressure_pa=hectopascals_to_pascals(data.get("surface_pressure")),
            wind_speed_m_s=kilometers_per_hour_to_meters_per_second(data.get("wind_speed_10m")),
            wind_direction_deg=data.get("wind_direction_10m"),
            wind_gust_m_s=kilometers_per_hour_to_meters_per_second(data.get("wind_gusts_10m")),
        )

    @classmethod
    def _hourly_forecast(
        cls, data: dict[str, Any], zone: ZoneInfo | None = None
    ) -> tuple[HourlyForecast, ...]:
        times = data.get("time", [])
        result: list[HourlyForecast] = []
        for index, timestamp in enumerate(times):
            at = cls._parse_time(timestamp, zone)
            if zone is not None and result and at <= result[-1].timestamp:
                at = cls._parse_time(timestamp, zone, fold=1)
            result.append(
                HourlyForecast(
                    timestamp=at,
                    temperature_k=celsius_to_kelvin(cls._at(data, "temperature_2m", index)),
                    apparent_temperature_k=celsius_to_kelvin(
                        cls._at(data, "apparent_temperature", index)
                    ),
                    precipitation_probability=percent_to_ratio(
                        cls._at(data, "precipitation_probability", index)
                    ),
                    precipitation_m=millimeters_to_meters(cls._at(data, "precipitation", index)),
                    condition=cls._condition(cls._at(data, "weather_code", index)),
                    cloud_cover=percent_to_ratio(cls._at(data, "cloud_cover", index)),
                    wind_speed_m_s=kilometers_per_hour_to_meters_per_second(
                        cls._at(data, "wind_speed_10m", index)
                    ),
                )
            )
        return tuple(result)

    @classmethod
    def _daily_forecast(
        cls, data: dict[str, Any], zone: ZoneInfo | None = None
    ) -> tuple[DailyForecast, ...]:
        result = []
        for index, day in enumerate(data.get("time", [])):
            sunrise = cls._at(data, "sunrise", index)
            sunset = cls._at(data, "sunset", index)
            result.append(
                DailyForecast(
                    date=date.fromisoformat(day),
                    condition=cls._condition(cls._at(data, "weather_code", index)),
                    temperature_high_k=celsius_to_kelvin(
                        cls._at(data, "temperature_2m_max", index)
                    ),
                    temperature_low_k=celsius_to_kelvin(cls._at(data, "temperature_2m_min", index)),
                    sunrise=cls._parse_time(sunrise, zone) if sunrise else None,
                    sunset=cls._parse_time(sunset, zone) if sunset else None,
                    precipitation_probability=percent_to_ratio(
                        cls._at(data, "precipitation_probability_max", index)
                    ),
                    wind_speed_max_m_s=kilometers_per_hour_to_meters_per_second(
                        cls._at(data, "wind_speed_10m_max", index)
                    ),
                )
            )
        return tuple(result)

    @staticmethod
    def _parse_time(value: str, zone: ZoneInfo | None, *, fold: int = 0) -> datetime:
        at = datetime.fromisoformat(value)
        if zone is None:
            return at
        if at.utcoffset() is None:
            at = at.replace(tzinfo=zone, fold=fold)
        return at.astimezone(UTC)

    @staticmethod
    def _at(data: dict[str, Any], key: str, index: int) -> Any:
        values = data.get(key, [])
        return values[index] if index < len(values) else None

    @staticmethod
    def _request_params(location: WeatherLocation) -> dict[str, str | float | int]:
        return {
            "latitude": location.latitude,
            "longitude": location.longitude,
            "timezone": "auto",
            "current": (
                "temperature_2m,apparent_temperature,relative_humidity_2m,precipitation,"
                "rain,showers,snowfall,weather_code,cloud_cover,pressure_msl,surface_pressure,"
                "wind_speed_10m,wind_direction_10m,wind_gusts_10m"
            ),
            "hourly": (
                "temperature_2m,apparent_temperature,precipitation_probability,precipitation,"
                "weather_code,cloud_cover,wind_speed_10m"
            ),
            "daily": (
                "weather_code,temperature_2m_max,temperature_2m_min,sunrise,sunset,"
                "precipitation_probability_max,wind_speed_10m_max"
            ),
            "forecast_days": 7,
        }

# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Normalized provider-independent weather domain models."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum, StrEnum


class WeatherCondition(Enum):
    UNKNOWN = "unknown"
    CLEAR = "clear"
    PARTLY_CLOUDY = "partly_cloudy"
    CLOUDY = "cloudy"
    FOG = "fog"
    DRIZZLE = "drizzle"
    RAIN = "rain"
    FREEZING_RAIN = "freezing_rain"
    SNOW = "snow"
    THUNDERSTORM = "thunderstorm"


@dataclass(frozen=True, slots=True)
class WeatherLocation:
    latitude: float
    longitude: float
    name: str
    source: str


@dataclass(frozen=True, slots=True)
class WeatherSource:
    provider_id: str
    display_name: str
    model: str | None = None


@dataclass(frozen=True, slots=True)
class CurrentWeather:
    temperature_k: float | None = None
    apparent_temperature_k: float | None = None
    relative_humidity: float | None = None
    condition: WeatherCondition = WeatherCondition.UNKNOWN
    precipitation_m: float | None = None
    rain_m: float | None = None
    showers_m: float | None = None
    snowfall_m: float | None = None
    cloud_cover: float | None = None
    pressure_msl_pa: float | None = None
    surface_pressure_pa: float | None = None
    wind_speed_m_s: float | None = None
    wind_direction_deg: float | None = None
    wind_gust_m_s: float | None = None


@dataclass(frozen=True, slots=True)
class HourlyForecast:
    timestamp: datetime
    temperature_k: float | None = None
    apparent_temperature_k: float | None = None
    precipitation_probability: float | None = None
    precipitation_m: float | None = None
    condition: WeatherCondition = WeatherCondition.UNKNOWN
    cloud_cover: float | None = None
    wind_speed_m_s: float | None = None


@dataclass(frozen=True, slots=True)
class DailyForecast:
    date: date
    condition: WeatherCondition = WeatherCondition.UNKNOWN
    temperature_high_k: float | None = None
    temperature_low_k: float | None = None
    sunrise: datetime | None = None
    sunset: datetime | None = None
    precipitation_probability: float | None = None
    wind_speed_max_m_s: float | None = None


@dataclass(frozen=True, slots=True)
class WeatherState:
    latitude: float
    longitude: float
    location_name: str
    location_source: str
    source: WeatherSource
    fetched_at: float
    current: CurrentWeather
    hourly: tuple[HourlyForecast, ...] = ()
    daily: tuple[DailyForecast, ...] = ()


@dataclass(frozen=True)
class WeatherCity:
    name: str
    latitude: float
    longitude: float


@dataclass(frozen=True)
class CityWeatherHours:
    city: WeatherCity
    times: tuple[int, ...]
    temperature_c: tuple[float | None, ...]
    wind_kmh: tuple[float | None, ...]
    precipitation_mm: tuple[float | None, ...]


@dataclass(frozen=True, slots=True)
class TimedLocation:
    """Coordinates in decimal degrees and an offset-aware forecast time."""

    latitude: float
    longitude: float
    time: datetime

    def __post_init__(self) -> None:
        if not -90 <= self.latitude <= 90 or not -180 <= self.longitude <= 180:
            raise ValueError("Forecast coordinates are out of range")
        if self.time.utcoffset() is None:
            raise ValueError("Forecast time must include a UTC offset")


@dataclass(frozen=True, slots=True)
class TimedForecast:
    """The closest available hourly forecast for a requested location and time."""

    location: TimedLocation
    valid_at: datetime
    temperature_c: float | None
    rain_probability_percent: float | None
    wind_kmh: float | None
    condition: WeatherCondition


class MoonPhase(StrEnum):
    """Names of the eight conventional lunar phases."""

    NEW_MOON = "new_moon"
    WAXING_CRESCENT = "waxing_crescent"
    FIRST_QUARTER = "first_quarter"
    WAXING_GIBBOUS = "waxing_gibbous"
    FULL_MOON = "full_moon"
    WANING_GIBBOUS = "waning_gibbous"
    LAST_QUARTER = "last_quarter"
    WANING_CRESCENT = "waning_crescent"

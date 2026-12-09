# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Normalized provider-independent weather domain models."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum, StrEnum


class WeatherCondition(Enum):
    """! @brief Represent normalized weather categories, including unknown provider conditions."""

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
    """! @brief Identify a named forecast point in decimal degrees north and east.

    The source records where the location came from.
    """

    latitude: float
    longitude: float
    name: str
    source: str


@dataclass(frozen=True, slots=True)
class WeatherSource:
    """! @brief Identify a forecast provider by stable ID, display name, and optional model."""

    provider_id: str
    display_name: str
    model: str | None = None


@dataclass(frozen=True, slots=True)
class CurrentWeather:
    """! @brief Represent normalized current conditions with optional measurements.

    Temperatures are kelvin, precipitation depths are meters, and pressures are
    pascals. Wind speeds are meters per second and directions are degrees.
    Humidity and cloud cover are ratios on a 0-to-1 scale.
    """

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
    """! @brief Represent one forecast hour with normalized condition and measurements.

    Temperatures are kelvin, precipitation is meters, and wind is meters per second.
    Probability and cloud cover are 0-to-1 ratios. The provider supplies the timestamp.
    """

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
    """! @brief Represent one calendar day's forecast, including high, low, sunrise, and sunset.

    Temperatures are kelvin, wind is meters per second, and probability is a ratio.
    The provider supplies the calendar date and optional sunrise and sunset instants.
    """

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
    """! @brief Collect current, hourly, and daily data for a geographic forecast point.

    Coordinates are in decimal degrees and fetched_at is Unix seconds.
    """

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
    """! @brief Identify a city by name and coordinates in decimal degrees north and east."""

    name: str
    latitude: float
    longitude: float


@dataclass(frozen=True)
class CityWeatherHours:
    """! @brief Store a city's aligned hourly readings indexed by UTC Unix seconds.

    Temperature is Celsius, wind is km/h, and precipitation is millimeters
    accumulated over the preceding hour. A missing reading is None.
    """

    city: WeatherCity
    times: tuple[int, ...]
    temperature_c: tuple[float | None, ...]
    wind_kmh: tuple[float | None, ...]
    precipitation_mm: tuple[float | None, ...]


@dataclass(frozen=True, slots=True)
class TimedLocation:
    """! @brief Coordinates in decimal degrees and an offset-aware forecast time."""

    latitude: float
    longitude: float
    time: datetime

    def __post_init__(self) -> None:
        """! @brief Validate the requested geographic coordinates and forecast time.

        @param self Timed forecast request.
        @exception ValueError If coordinates are out of range or the time has no UTC offset.
        """
        if not -90 <= self.latitude <= 90 or not -180 <= self.longitude <= 180:
            raise ValueError("Forecast coordinates are out of range")
        if self.time.utcoffset() is None:
            raise ValueError("Forecast time must include a UTC offset")


@dataclass(frozen=True, slots=True)
class TimedForecast:
    """! @brief The closest available hourly forecast for a requested location and time.

    valid_at is the selected forecast hour in UTC. Temperature is Celsius, rain
    probability is a percentage, and wind speed is kilometers per hour.
    """

    location: TimedLocation
    valid_at: datetime
    temperature_c: float | None
    rain_probability_percent: float | None
    wind_kmh: float | None
    condition: WeatherCondition


class MoonPhase(StrEnum):
    """! @brief Names of the eight conventional lunar phases."""

    NEW_MOON = "new_moon"
    WAXING_CRESCENT = "waxing_crescent"
    FIRST_QUARTER = "first_quarter"
    WAXING_GIBBOUS = "waxing_gibbous"
    FULL_MOON = "full_moon"
    WANING_GIBBOUS = "waning_gibbous"
    LAST_QUARTER = "last_quarter"
    WANING_CRESCENT = "waning_crescent"

"""Public types for normalized weather forecasts."""

from weatherforge.forecast import WeatherProviderIf
from weatherforge.models import (
    CurrentWeather,
    DailyForecast,
    HourlyForecast,
    WeatherCondition,
    WeatherLocation,
    WeatherSource,
    WeatherState,
)

__all__ = [
    "CurrentWeather",
    "DailyForecast",
    "HourlyForecast",
    "WeatherCondition",
    "WeatherLocation",
    "WeatherProviderIf",
    "WeatherSource",
    "WeatherState",
]

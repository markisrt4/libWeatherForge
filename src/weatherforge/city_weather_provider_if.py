"""! @brief Provider-independent contract for hourly city weather."""

from abc import ABC, abstractmethod

from weatherforge.models import CityWeatherHours, WeatherCity


class CityWeatherProviderIf(ABC):
    """! @brief Retrieve hourly weather series for named coordinates."""

    @abstractmethod
    def hourly(self, cities: tuple[WeatherCity, ...]) -> tuple[CityWeatherHours, ...]:
        """! @brief Return UTC hourly series for the requested cities in input order.

        @param self City forecast adapter.
        @param cities Named locations in decimal degrees.
        @return Hourly temperatures in Celsius, winds in km/h, and precipitation in mm.
        """

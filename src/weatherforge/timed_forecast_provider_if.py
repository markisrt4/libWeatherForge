"""! @brief Provider-independent contract for coordinate and time forecasts."""

from abc import ABC, abstractmethod

from weatherforge.models import TimedForecast, TimedLocation


class TimedForecastProviderIf(ABC):
    """! @brief Retrieve hourly forecasts for explicit coordinate and time pairs."""

    @abstractmethod
    def forecast(self, locations: tuple[TimedLocation, ...]) -> tuple[TimedForecast, ...]:
        """! @brief Return the closest hourly forecast within one hour, in input order.

        @param self Timed forecast adapter.
        @param locations Coordinates and requested times with UTC offsets.
        @return Forecasts with the actual selected hour in UTC.
        """

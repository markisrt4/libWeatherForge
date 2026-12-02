"""Provider-independent contract for active weather alerts."""

from abc import ABC, abstractmethod

from weatherforge.models import WeatherLocation
from weatherforge.weather_alert import WeatherAlert


class WeatherAlertProviderIf(ABC):
    """Retrieve active alerts for a location."""

    @property
    @abstractmethod
    def provider_id(self) -> str:
        """Return the stable provider identifier.

        @return Identifier for the alert provider.
        """

    @abstractmethod
    def active_alerts(self, location: WeatherLocation) -> tuple[WeatherAlert, ...]:
        """Return active alerts reported for the given location.

        @param location Geographic location to query.
        @return Normalized alerts from the provider.
        """

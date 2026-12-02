# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Contract implemented by normalized weather providers."""

from __future__ import annotations

from abc import ABC, abstractmethod

from weatherforge.models import WeatherLocation, WeatherState


class WeatherProviderIf(ABC):
    """Fetch weather without exposing provider-specific transport details."""

    @property
    @abstractmethod
    def provider_id(self) -> str:
        """Return the stable provider identifier.

        @return Identifier for the forecast provider.
        """

    @abstractmethod
    def refresh(self, location: WeatherLocation) -> WeatherState:
        """Fetch fresh, normalized weather for the given location.

        @param location Geographic location to query.
        @return Current conditions and forecast for the location.
        """

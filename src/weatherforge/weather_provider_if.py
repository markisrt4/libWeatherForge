# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Contract implemented by normalized weather providers."""

from __future__ import annotations

from abc import ABC, abstractmethod

from weatherforge.models import WeatherLocation, WeatherState


class WeatherProviderIf(ABC):
    """! @brief Fetch weather without exposing provider-specific transport details."""

    @property
    @abstractmethod
    def provider_id(self) -> str:
        """! @brief Return the stable provider identifier.

        @param self Point forecast adapter.
        @return Identifier for the forecast provider.
        """

    @abstractmethod
    def refresh(self, location: WeatherLocation) -> WeatherState:
        """! @brief Fetch fresh, normalized weather for the given location.

        @param self Point forecast adapter.
        @param location Geographic location to query.
        @return Current conditions and forecast for the location.
        """

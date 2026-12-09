# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT
"""! @brief National Weather Service active-alert provider."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any, TypeVar

import requests

from weatherforge.models import WeatherLocation
from weatherforge.weather_alert import (
    WeatherAlert,
    WeatherAlertCertainty,
    WeatherAlertSeverity,
    WeatherAlertUrgency,
)
from weatherforge.weather_alert_provider_if import WeatherAlertProviderIf

AlertLevel = TypeVar("AlertLevel", bound=StrEnum)


class NwsWeatherAlertProvider(WeatherAlertProviderIf):
    """! @brief Fetch and normalize active alerts from the US National Weather Service."""

    URL = "https://api.weather.gov/alerts/active"
    USER_AGENT = "(https://github.com/markisrt4/libWeatherForge, libWeatherForge)"

    def __init__(
        self,
        *,
        timeout_seconds: float = 10.0,
        session: requests.Session | None = None,
        user_agent: str = USER_AGENT,
    ) -> None:
        """! @brief Configure an HTTP adapter for the NWS active-alert endpoint.

        @param self NWS alert adapter.
        @param timeout_seconds Requests timeout for an alert query, in seconds.
        @param session Optional caller-owned HTTP session. A new session is owned by the provider.
        @param user_agent Identifier sent in the User-Agent header on NWS requests.
        """
        self._timeout_seconds = timeout_seconds
        self._owns_session = session is None
        self._session = session if session is not None else requests.Session()
        self._user_agent = user_agent

    def close(self) -> None:
        """! @brief Close the HTTP session created by this provider.

        @param self NWS alert adapter.
        """
        if self._owns_session:
            self._session.close()

    @property
    def provider_id(self) -> str:
        """! @brief Identify the US National Weather Service alert adapter.

        @param self NWS alert adapter.
        @return Stable provider key nws.
        """
        return "nws"

    def active_alerts(self, location: WeatherLocation) -> tuple[WeatherAlert, ...]:
        """! @brief Query the NWS active-alert feed by latitude and longitude.

        Unknown classifications map to their corresponding unknown enum value.

        @param self NWS alert adapter.
        @param location Geographic point in decimal degrees north and east.
        @return Normalized alerts in provider order, with the provider's timestamp offsets.
        @exception ValueError If the feed or a required alert identifier or timestamp is invalid.
        @exception requests.RequestException If the NWS request fails.
        """
        response = self._session.get(
            self.URL,
            params={"point": f"{location.latitude},{location.longitude}"},
            headers={"User-Agent": self._user_agent, "Accept": "application/geo+json"},
            timeout=self._timeout_seconds,
        )
        response.raise_for_status()
        payload = response.json()
        features = payload.get("features") if isinstance(payload, dict) else None
        if not isinstance(features, list):
            raise ValueError("NWS returned incomplete alert data")  # noqa: TRY004 — Invalid upstream data
        return tuple(self._alert(feature) for feature in features)

    @classmethod
    def _alert(cls, feature: object) -> WeatherAlert:
        if not isinstance(feature, dict):
            raise ValueError("NWS alert feature is invalid")  # noqa: TRY004 — Invalid upstream data
        p: Any = feature.get("properties")
        if not isinstance(p, dict):
            raise ValueError("NWS alert is missing properties")  # noqa: TRY004 — Invalid upstream data
        identifier = feature.get("id") or p.get("id")
        if not isinstance(identifier, str) or not identifier:
            raise ValueError("NWS alert is missing an id")
        return WeatherAlert(
            identifier=identifier,
            event=cls._text(p.get("event"), "Weather Alert"),
            headline=cls._text(p.get("headline"), cls._text(p.get("event"), "Weather Alert")),
            description=cls._text(p.get("description"), ""),
            instruction=cls._optional_text(p.get("instruction")),
            severity=cls._enum(WeatherAlertSeverity.UNKNOWN, p.get("severity")),
            urgency=cls._enum(WeatherAlertUrgency.UNKNOWN, p.get("urgency")),
            certainty=cls._enum(WeatherAlertCertainty.UNKNOWN, p.get("certainty")),
            effective_at=cls._datetime(p.get("effective"), "effective"),
            onset_at=cls._optional_datetime(p.get("onset")),
            expires_at=cls._optional_datetime(p.get("expires")),
            sender=cls._text(p.get("senderName") or p.get("sender"), "National Weather Service"),
            source="nws",
        )

    @staticmethod
    def _enum(default: AlertLevel, value: object) -> AlertLevel:
        try:
            return type(default)(str(value).lower())
        except ValueError:
            return default

    @staticmethod
    def _text(v: object, f: str) -> str:
        return v.strip() if isinstance(v, str) and v.strip() else f

    @classmethod
    def _optional_text(cls, v: object) -> str | None:
        x = cls._text(v, "")
        return x or None

    @staticmethod
    def _datetime(v: object, field: str) -> datetime:
        if not isinstance(v, str) or not v:
            raise ValueError(f"NWS alert is missing {field}")
        x = datetime.fromisoformat(v)
        if x.tzinfo is None:
            raise ValueError(f"NWS alert {field} must include a timezone")
        return x

    @classmethod
    def _optional_datetime(cls, v: object) -> datetime | None:
        return None if v is None else cls._datetime(v, "timestamp")

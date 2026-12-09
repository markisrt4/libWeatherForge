"""! @brief Persistent point forecasts and offline fallback."""

import json
import math
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from datetime import date, datetime
from hashlib import sha256
from pathlib import Path
from threading import Lock
from typing import Any

import requests

from weatherforge._atomic_cache import write_atomic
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


@dataclass(frozen=True, slots=True)
class CachedForecast:
    """! @brief A normalized forecast with its cache and freshness status."""

    state: WeatherState
    from_cache: bool
    stale: bool


def _encode_value(value: object) -> str:
    if isinstance(value, WeatherCondition):
        return value.value
    if isinstance(value, date):
        return value.isoformat()
    raise TypeError(f"Unsupported forecast value: {type(value).__name__}")


def _with_condition(row: dict[str, Any]) -> dict[str, Any]:
    return {**row, "condition": WeatherCondition(row["condition"])}


def _decode(data: bytes) -> WeatherState:
    payload = json.loads(data)
    hourly = tuple(
        HourlyForecast(
            **{**_with_condition(row), "timestamp": datetime.fromisoformat(row["timestamp"])}
        )
        for row in payload["hourly"]
    )
    daily = []
    for row in payload["daily"]:
        values = _with_condition(row)
        values["date"] = date.fromisoformat(row["date"])
        for key in ("sunrise", "sunset"):
            values[key] = datetime.fromisoformat(row[key]) if row[key] is not None else None
        daily.append(DailyForecast(**values))
    return WeatherState(
        **{
            **payload,
            "source": WeatherSource(**payload["source"]),
            "current": CurrentWeather(**_with_condition(payload["current"])),
            "hourly": hourly,
            "daily": tuple(daily),
        }
    )


class ForecastCache:
    """! @brief Persist normalized point forecasts by provider and coordinates."""

    def __init__(
        self,
        provider: WeatherProviderIf,
        cache_root: str | Path,
        *,
        clock: Callable[[], float] = time.time,
    ) -> None:
        """! @brief Configure a disk cache for normalized point forecasts.

        @param self Forecast cache instance.
        @param provider Caller-managed adapter used for refresh and cache identity.
        @param cache_root Directory for per-provider and per-coordinate forecast files.
        @param clock Callable returning Unix seconds for freshness comparisons.
        """
        self._provider = provider
        self._root = Path(cache_root)
        self._clock = clock
        self._lock = Lock()

    def get(
        self,
        location: WeatherLocation,
        max_age_seconds: float,
        *,
        offline: bool = False,
    ) -> CachedForecast:
        """! @brief Reuse fresh data, refresh stale data, and fall back when unavailable.

        The instance lock serializes cache reads and refreshes. Unreadable or mismatched
        entries are treated as misses. A usable stale entry is returned on a refresh error.

        @param self Forecast cache instance.
        @param location Named geographic location in decimal degrees north and east.
        @param max_age_seconds Maximum nonnegative age for considering cached data fresh, in
            seconds.
        @param offline Skip network refreshes and use a readable cached entry regardless of age.
        @return Normalized forecast with cache and freshness flags.
        @exception ValueError If coordinates or age are invalid or refresh data is invalid without a
            fallback.
        @exception RuntimeError If offline data is missing or the provider cannot refresh without a
            fallback.
        @exception requests.RequestException If the provider request fails without a cached
            fallback.
        @exception OSError If the refreshed forecast cannot be written to the cache.
        """
        if not math.isfinite(max_age_seconds) or max_age_seconds < 0:
            raise ValueError("Maximum forecast age must be finite and nonnegative")
        if not -90 <= location.latitude <= 90 or not -180 <= location.longitude <= 180:
            raise ValueError("Forecast coordinates are out of range")
        key = json.dumps(
            [self._provider.provider_id, float(location.latitude), float(location.longitude)]
        )
        path = self._root / f"forecast-v1-{sha256(key.encode()).hexdigest()}.json"
        with self._lock:
            cached = self._read(path, location)
            if cached is not None:
                stale = self._clock() - cached.fetched_at > max_age_seconds
                if offline or not stale:
                    return CachedForecast(cached, from_cache=True, stale=stale)
            if offline:
                raise RuntimeError("Offline mode: no cached forecast for this location")
            try:
                fresh = self._provider.refresh(location)
            except (requests.RequestException, ValueError, RuntimeError):
                if cached is None:
                    raise
                return CachedForecast(cached, from_cache=True, stale=True)
            data = json.dumps(asdict(fresh), default=_encode_value).encode("utf-8")
            write_atomic(path, data)
            return CachedForecast(fresh, from_cache=False, stale=False)

    def _read(self, path: Path, location: WeatherLocation) -> WeatherState | None:
        try:
            state = _decode(path.read_bytes())
            if (
                (state.latitude, state.longitude) != (location.latitude, location.longitude)
                or state.source.provider_id != self._provider.provider_id
                or not math.isfinite(state.fetched_at)
            ):
                return None
        except (OSError, KeyError, TypeError, ValueError):
            return None
        return replace(state, location_name=location.name, location_source=location.source)

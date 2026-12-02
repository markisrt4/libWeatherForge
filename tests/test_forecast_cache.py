# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Forecast freshness and offline fallback cases adapted from OpenRoadCode."""

from datetime import UTC, date, datetime
from unittest.mock import Mock

import pytest

from weatherforge.forecast_cache import ForecastCache
from weatherforge.models import (
    CurrentWeather,
    DailyForecast,
    HourlyForecast,
    WeatherCondition,
    WeatherLocation,
    WeatherSource,
    WeatherState,
)

LOCATION = WeatherLocation(1, 2, "Test", "test")
VALID_AT = datetime(2026, 12, 2, tzinfo=UTC)
STATE = WeatherState(
    1,
    2,
    "Test",
    "test",
    WeatherSource("test", "Test"),
    100.0,
    CurrentWeather(condition=WeatherCondition.RAIN),
    (HourlyForecast(VALID_AT, precipitation_m=0.001),),
    (DailyForecast(date(2026, 12, 2), sunrise=VALID_AT),),
)


def test_fresh_forecast_is_reused_across_cache_instances(tmp_path):
    provider = Mock(provider_id="test")
    provider.refresh.return_value = STATE
    cache = ForecastCache(provider, tmp_path, clock=lambda: 105)

    assert cache.get(LOCATION, 10).from_cache is False
    result = ForecastCache(provider, tmp_path, clock=lambda: 105).get(LOCATION, 10)

    assert result.state == STATE
    assert result.from_cache and not result.stale
    provider.refresh.assert_called_once_with(LOCATION)


def test_stale_forecast_is_available_on_refresh_failure_or_offline(tmp_path):
    provider = Mock(provider_id="test")
    provider.refresh.side_effect = [STATE, RuntimeError("upstream unavailable")]
    cache = ForecastCache(provider, tmp_path, clock=lambda: 1000)
    cache.get(LOCATION, 10)

    fallback = cache.get(LOCATION, 10)
    offline = cache.get(LOCATION, 10, offline=True)

    assert fallback == offline
    assert offline.state == STATE and offline.from_cache and offline.stale
    assert provider.refresh.call_count == 2


def test_offline_without_matching_location_never_calls_provider(tmp_path):
    provider = Mock(provider_id="test")
    provider.refresh.return_value = STATE
    cache = ForecastCache(provider, tmp_path)
    cache.get(LOCATION, 10)
    with pytest.raises(RuntimeError, match="no cached forecast"):
        cache.get(WeatherLocation(1, 3, "Other", "test"), 0, offline=True)
    provider.refresh.assert_called_once_with(LOCATION)


def test_negative_stale_age_is_rejected(tmp_path):
    provider = Mock()
    with pytest.raises(ValueError):
        ForecastCache(provider, tmp_path).get(LOCATION, -1)
    provider.refresh.assert_not_called()

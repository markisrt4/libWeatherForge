# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Timed forecast selection regressions."""

from datetime import UTC, datetime, timedelta
from unittest.mock import Mock

import pytest

from weatherforge.models import TimedLocation, WeatherCondition
from weatherforge.timed_forecast import TimedForecastProvider

NOW = datetime(2026, 10, 3, 12, tzinfo=UTC)


def hourly(temperature=10):
    return {
        "hourly": {
            "time": [NOW.timestamp() + i * 3600 for i in range(4)],
            "temperature_2m": [temperature] * 4,
            "precipitation_probability": [0, 20, 40, 60],
            "wind_speed_10m": [15] * 4,
            "weather_code": [71] * 4,
        }
    }


def test_batch_uses_utc_and_selects_requested_hour() -> None:
    session = Mock()
    points = (TimedLocation(42, -84, NOW), TimedLocation(42, -82, NOW + timedelta(hours=2)))
    session.get.return_value.json.return_value = [hourly(i) for i in range(len(points))]
    result = TimedForecastProvider(session).forecast(points)
    params = session.get.call_args.kwargs["params"]
    assert params["timezone"] == "UTC"
    assert params["timeformat"] == "unixtime"
    assert len(params["latitude"].split(",")) == len(points)
    session.get.assert_called_once()
    assert result[-1].rain_probability_percent == 40
    assert result[-1].condition is WeatherCondition.SNOW
    assert result[-1].valid_at == points[-1].time
    assert result[-1].temperature_c == len(points) - 1


def test_null_and_nonfinite_values_remain_unavailable_not_zero() -> None:
    session = Mock()
    payload = hourly()
    payload["hourly"]["temperature_2m"] = [None] * 4
    payload["hourly"]["wind_speed_10m"] = [float("nan")] * 4
    payload["hourly"]["precipitation_probability"] = [101] * 4
    session.get.return_value.json.return_value = payload
    point = (TimedLocation(42, -83, NOW),)
    result = TimedForecastProvider(session).forecast(point)[0]
    assert result.temperature_c is None
    assert result.wind_kmh is None
    assert result.rain_probability_percent is None


@pytest.mark.parametrize("payload", [{}, [], {"hourly": {"time": [NOW.timestamp() - 7200]}}])
def test_incomplete_or_out_of_range_forecasts_fail(payload):
    session = Mock()
    session.get.return_value.json.return_value = payload
    points = (TimedLocation(42, -83, NOW),)
    with pytest.raises(ValueError):
        TimedForecastProvider(session).forecast(points)

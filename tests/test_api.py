"""Exercise the REST contracts using in-process HTTP and provider fixtures."""

from datetime import UTC, datetime, timedelta
from unittest.mock import Mock

import pytest
import requests

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient

from weatherforge.api import create_app
from weatherforge.api.app import (
    alert_provider,
    city_provider,
    layer_provider,
    radar_provider,
    timed_provider,
)
from weatherforge.models import CityWeatherHours
from weatherforge.radar_provider_if import RadarFrame
from weatherforge.timed_forecast import TimedForecastProvider

AT = datetime(2026, 12, 2, 18, tzinfo=UTC)
COORDINATES = {"latitude": 42.33, "longitude": -83.05}


def test_forecast_uses_local_daily_dates_utc_hours_and_offline_cache(tmp_path, monkeypatch):
    payload = {
        "timezone": "America/Detroit",
        "current": {"temperature_2m": 0},
        "hourly": {"time": ["2026-12-02T13:00"], "precipitation_probability": [25]},
        "daily": {"time": ["2026-12-02"], "sunrise": ["2026-12-02T07:45"]},
    }
    original = requests.Session.get
    calls = []

    def get(session, url, **kwargs):
        if "open-meteo" not in url:
            return original(session, url, **kwargs)
        calls.append(url)
        return Mock(**{"json.return_value": payload})

    monkeypatch.setattr(requests.Session, "get", get)
    with TestClient(create_app(tmp_path)) as client:
        response = client.get("/v1/forecast", params=COORDINATES)
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["hourly"][0]["timestamp"] == "2026-12-02T18:00:00Z"
        assert data["hourly"][0]["precipitation_probability_fraction"] == 0.25
        assert data["daily"][0]["date"] == "2026-12-02"
        assert data["daily"][0]["sunrise"] == "2026-12-02T12:45:00Z"
        assert data["current"]["temperature_k"] == 273.15
        assert data["current"]["wind_speed_m_s"] is None
        assert data["from_cache"] is False
    with TestClient(create_app(tmp_path)) as client:
        response = client.get("/v1/forecast", params={**COORDINATES, "offline": True})
        assert response.status_code == 200
        assert response.json()["from_cache"] is True
    assert len(calls) == 1


def test_timed_forecasts_keep_order_and_return_per_item_unavailable(tmp_path):
    app = create_app(tmp_path)
    session = Mock()
    hourly = {"time": [AT.timestamp()], "temperature_2m": [0], "weather_code": [71]}
    session.get.return_value.json.return_value = [{"hourly": hourly}, {"hourly": hourly}]
    app.dependency_overrides[timed_provider] = lambda: TimedForecastProvider(session)
    request = [
        {**COORDINATES, "at": "2026-12-02T13:00:00-05:00"},
        {**COORDINATES, "at": (AT + timedelta(days=10)).isoformat()},
    ]
    with TestClient(app) as client:
        response = client.post("/v1/timed-forecasts", json=request)
        assert response.status_code == 200, response.text
        first, second = response.json()["results"]
        assert first["request"]["at"] == first["forecast"]["valid_at"] == "2026-12-02T18:00:00Z"
        assert first["forecast"]["condition"] == "snow"
        assert first["forecast"]["temperature_c"] == 0
        assert second["status"] == "unavailable" and second["forecast"] is None
        assert client.post("/v1/timed-forecasts", json=[]).status_code == 422
        assert (
            client.post("/v1/timed-forecasts", json=[{**COORDINATES, "at": 1234}]).status_code
            == 422
        )
        assert client.get("/v1/forecast", params={**COORDINATES, "latitude": 91}).status_code == 422
    session.get.assert_called_once()


def test_city_alerts_and_upstream_timeouts(tmp_path):
    app = create_app(tmp_path)
    city = Mock()
    city.hourly.side_effect = lambda cities: (
        CityWeatherHours(cities[0], (int(AT.timestamp()),), (0,), (None,), (0,)),
    )
    alerts = Mock(provider_id="nws")
    alerts.active_alerts.return_value = ()
    app.dependency_overrides[city_provider] = lambda: city
    app.dependency_overrides[alert_provider] = lambda: alerts
    with TestClient(app) as client:
        result = client.post("/v1/city-weather", json=[{**COORDINATES, "name": "Detroit"}])
        assert result.status_code == 200, result.text
        assert result.json()["results"][0]["times"] == ["2026-12-02T18:00:00Z"]
        assert client.get("/v1/alerts", params=COORDINATES).json() == {
            "provider_id": "nws",
            "coverage": "unknown",
            "alerts": [],
        }
        alerts.active_alerts.side_effect = requests.Timeout("internal upstream URL")
        error = client.get("/v1/alerts", params=COORDINATES)
        assert error.status_code == 504
        assert error.json() == {"detail": "Provider timed out"}


def test_radar_and_model_frames_use_registered_png_urls(tmp_path, monkeypatch):
    pytest.importorskip("PIL")
    app = create_app(tmp_path)
    radar = RadarFrame(int(AT.timestamp()), "https://tiles.example/{z}/{x}/{y}.png", 7)
    layer = RadarFrame(int(AT.timestamp()), "orc-hrrr-layer://test", 9)
    app.dependency_overrides[radar_provider] = lambda: Mock(
        provider_id="rainviewer", **{"get_frames.return_value": (radar,)}
    )
    app.dependency_overrides[layer_provider] = lambda: Mock(**{"get_frame.return_value": layer})
    png = b"\x89PNG\r\n\x1a\nfixture"
    model_render = Mock(return_value=png)
    monkeypatch.setattr("weatherforge.radar.hrrr_map_layers.render_model_layer", model_render)
    with TestClient(app) as client:
        rain_render = Mock(return_value=png)
        app.state.rainviewer.render = rain_render
        payload = client.get("/v1/radar/frames").json()["frames"][0]
        path = payload["tile_url"].format(z=1, x=0, y=0)
        assert "tiles.example" not in str(payload)
        response = client.get(path)
        assert response.headers["content-type"] == "image/png"
        assert response.content == png
        assert (
            client.get(path, headers={"If-None-Match": response.headers["ETag"]}).status_code == 304
        )
        assert client.get("/v1/tiles/unknown/1/0/0.png").status_code == 404
        assert client.get(payload["tile_url"].format(z=1, x=3, y=0)).status_code == 422
        wind = client.get("/v1/model-layers/wind/frame").json()
        assert wind["kind"] == "wind"
        response = client.get(wind["tile_url"].format(z=1, x=0, y=0))
        assert response.status_code == 200 and response.content == png
        model_render.assert_called_once_with(layer, app.state.numeric, 1, 0, 0)


def test_moon_accepts_offset_times_and_rejects_naive_input(tmp_path):
    pytest.importorskip("astronomy")
    with TestClient(create_app(tmp_path)) as client:
        response = client.get("/v1/moon", params={"at": "2024-04-08T14:21:00-04:00"})
        assert response.status_code == 200, response.text
        cycle = response.json()
        assert cycle["phase"] == "new_moon"
        assert cycle["at"] == "2024-04-08T18:21:00Z"
        assert len(cycle["upcoming"]) == 4
        assert client.get("/v1/moon", params={"at": "2024-04-08T18:21:00"}).status_code == 422


def test_moon_position_returns_enu_and_validates_input(tmp_path):
    pytest.importorskip("astronomy")
    params = {**COORDINATES, "at": "2024-04-08T14:21:00-04:00", "altitude_m": 120}
    with TestClient(create_app(tmp_path)) as client:
        response = client.get("/v1/moon/position", params=params)
        assert response.status_code == 200, response.text
        position = response.json()
        assert position["at"] == "2024-04-08T18:21:00Z"
        assert position["altitude_m"] == 120
        assert position["phase"] == "new_moon"
        assert position["refraction"] is False
        assert position["azimuth_deg"] == pytest.approx(200.386, abs=0.01)
        assert set(position["direction_enu"]) == {"east", "north", "up"}
        assert client.get("/v1/moon/position", params={**params, "latitude": 91}).status_code == 422
        assert (
            client.get("/v1/moon/position", params={**params, "altitude_m": "inf"}).status_code
            == 422
        )
        assert (
            client.get(
                "/v1/moon/position", params={**params, "at": "2024-04-08T18:21:00"}
            ).status_code
            == 422
        )


def test_moon_track_returns_ordered_positions_and_bounds_samples(tmp_path):
    pytest.importorskip("astronomy")
    params = {
        **COORDINATES,
        "start": "2024-04-08T14:21:00-04:00",
        "duration_seconds": 650,
        "step_seconds": 300,
    }
    with TestClient(create_app(tmp_path)) as client:
        response = client.get("/v1/moon/track", params=params)
        assert response.status_code == 200, response.text
        samples = response.json()["samples"]
        assert [item["at"] for item in samples] == [
            "2024-04-08T18:21:00Z",
            "2024-04-08T18:26:00Z",
            "2024-04-08T18:31:00Z",
            "2024-04-08T18:31:50Z",
        ]
        assert samples[0]["direction_enu"] != samples[-1]["direction_enu"]
        assert client.get("/v1/moon/track", params={**params, "step_seconds": 1}).status_code == 422

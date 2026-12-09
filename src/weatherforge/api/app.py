"""! @brief Versioned weather endpoints backed by the library providers."""

import os
from collections import OrderedDict
from collections.abc import AsyncIterator, Iterator
from contextlib import ExitStack, asynccontextmanager, closing
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from threading import Lock
from typing import Annotated, Any, Literal

import requests
from fastapi import Body, Depends, FastAPI, HTTPException, Query, Request, Response

from weatherforge.api.schemas import (
    AlertResponse,
    City,
    CityResponse,
    ForecastResponse,
    FrameResponse,
    IsoInstant,
    MoonPositionResponse,
    MoonResponse,
    MoonTrackResponse,
    RadarResponse,
    TimedPoint,
    TimedResponse,
    wire,
)
from weatherforge.city import CityWeatherProvider
from weatherforge.forecast_cache import ForecastCache
from weatherforge.models import TimedLocation, WeatherCity, WeatherLocation
from weatherforge.providers.hrrr_map_layer import HrrrMapLayerProvider
from weatherforge.providers.hrrr_radar import HrrrRadarProvider
from weatherforge.providers.nws_weather_alert import NwsWeatherAlertProvider
from weatherforge.providers.open_meteo import OpenMeteoWeatherProvider
from weatherforge.providers.rainviewer_radar import RainViewerRadarProvider
from weatherforge.radar_provider_if import RadarFrame, RadarProviderIf
from weatherforge.timed_forecast import TimedForecastProvider

RadarKind = Literal["rainviewer", "hrrr"]
LayerKind = Literal["temperature", "wind"]
Palette = Literal["universal", "classic"]
LatitudeQuery = Annotated[float, Query(ge=-90, le=90)]
LongitudeQuery = Annotated[float, Query(ge=-180, le=180)]


def city_provider() -> Iterator[CityWeatherProvider]:
    """! @brief Provide a city forecast adapter for a single request.

    @return Iterator yielding the Open-Meteo city provider and closing it on exit.
    """
    with closing(CityWeatherProvider()) as provider:
        yield provider


def timed_provider() -> Iterator[TimedForecastProvider]:
    """! @brief Provide a timed forecast adapter for a single request.

    @return Iterator yielding the Open-Meteo timed provider and closing it on exit.
    """
    with closing(TimedForecastProvider()) as provider:
        yield provider


def alert_provider() -> Iterator[NwsWeatherAlertProvider]:
    """! @brief Provide a National Weather Service adapter for a single request.

    The WEATHERFORGE_NWS_USER_AGENT environment variable can override the default.

    @return Iterator yielding the configured NWS alert provider and closing it on exit.
    """
    user_agent = os.environ.get("WEATHERFORGE_NWS_USER_AGENT", NwsWeatherAlertProvider.USER_AGENT)
    with closing(NwsWeatherAlertProvider(user_agent=user_agent)) as provider:
        yield provider


def radar_provider(provider: RadarKind = "rainviewer") -> Iterator[RadarProviderIf]:
    """! @brief Provide the requested radar adapter for a single request.

    @param provider Radar catalog to query, either rainviewer or hrrr.
    @return Iterator yielding the selected adapter and closing it on exit.
    """
    adapter = RainViewerRadarProvider() if provider == "rainviewer" else HrrrRadarProvider()
    with closing(adapter) as source:
        yield source


def layer_provider() -> Iterator[HrrrMapLayerProvider]:
    """! @brief Provide an HRRR map layer adapter for a single request.

    @return Iterator yielding the HRRR map layer provider and closing it on exit.
    """
    with closing(HrrrMapLayerProvider()) as provider:
        yield provider


@dataclass(frozen=True, slots=True)
class _Frame:
    kind: str
    frame: RadarFrame


def create_app(cache_root: str | Path | None = None) -> FastAPI:
    """! @brief Construct the API and its process-local frame registry.

    @param cache_root Disk cache root, defaulting to WEATHERFORGE_CACHE_DIR or the user cache.
    @return FastAPI application that initializes shared providers and tile sources at startup.
    """
    root = Path(
        cache_root
        if cache_root is not None
        else os.environ.get(
            "WEATHERFORGE_CACHE_DIR", str(Path.home() / ".cache" / "weatherforge" / "api")
        )
    )
    frames: OrderedDict[str, _Frame] = OrderedDict()
    frame_lock = Lock()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        with ExitStack() as stack:
            point = stack.enter_context(closing(OpenMeteoWeatherProvider(utc_timestamps=True)))
            app.state.forecasts = ForecastCache(point, root / "forecast")
            try:
                from weatherforge.radar.hrrr_tile_renderer import HrrrTileRenderer
                from weatherforge.radar.hrrr_tiles import HrrrTileSource
                from weatherforge.radar.rainviewer_tiles import RainViewerTileSource
            except ModuleNotFoundError as error:
                if error.name != "PIL":
                    raise
                app.state.numeric = None
            else:
                session = stack.enter_context(requests.Session())
                app.state.numeric = HrrrTileSource(root / "hrrr-fields", session)
                app.state.hrrr = HrrrTileRenderer(root / "hrrr-tiles", app.state.numeric)
                app.state.rainviewer = stack.enter_context(
                    closing(RainViewerTileSource(root / "rainviewer-tiles"))
                )
            yield

    app = FastAPI(title="libWeatherForge", version="1", lifespan=lifespan)

    async def fail(_request: Request, error: Exception) -> Response:
        if isinstance(error, requests.Timeout):
            return _error(504, "Provider timed out")
        return _error(502, "Provider data is unavailable or invalid")

    for error_type in (
        requests.RequestException,
        ValueError,
        RuntimeError,
        KeyError,
        OSError,
        TypeError,
    ):
        app.add_exception_handler(error_type, fail)

    def frame_payload(kind: str, frame: RadarFrame) -> dict[str, Any]:
        key = sha256(f"{kind}:{frame.timestamp}:{frame.tile_url}".encode()).hexdigest()
        with frame_lock:
            frames[key] = _Frame(kind, frame)
            frames.move_to_end(key)
            if len(frames) > 512:
                frames.popitem(last=False)
        return {
            "id": key,
            "kind": kind,
            "valid_at": wire(datetime.fromtimestamp(frame.timestamp, UTC)),
            "max_zoom": frame.max_zoom,
            "tile_url": f"/v1/tiles/{key}/{{z}}/{{x}}/{{y}}.png",
        }

    @app.get("/v1/forecast", response_model=ForecastResponse)
    def forecast(
        request: Request,
        latitude: LatitudeQuery,
        longitude: LongitudeQuery,
        max_age_seconds: Annotated[int, Query(ge=0, le=86400)] = 600,
        offline: bool = False,
    ) -> dict[str, Any]:
        location = WeatherLocation(latitude, longitude, "Requested location", "api")
        try:
            result = request.app.state.forecasts.get(location, max_age_seconds, offline=offline)
        except RuntimeError as error:
            if offline:
                raise HTTPException(404, "No cached forecast for this location") from error
            raise
        data = wire(result.state)
        data["fetched_at"] = wire(datetime.fromtimestamp(result.state.fetched_at, UTC))
        data["from_cache"] = result.from_cache
        data["stale"] = result.stale
        return dict(data)

    @app.post("/v1/city-weather", response_model=CityResponse)
    def city_weather(
        cities: Annotated[list[City], Body(min_length=1, max_length=12)],
        provider: Annotated[CityWeatherProvider, Depends(city_provider)],
    ) -> dict[str, Any]:
        hourly = provider.hourly(
            tuple(WeatherCity(c.name, c.latitude, c.longitude) for c in cities)
        )
        return {
            "provider_id": "open_meteo",
            "results": [
                {
                    **{key: value for key, value in wire(item).items() if key != "times"},
                    "times": [wire(datetime.fromtimestamp(at, UTC)) for at in item.times],
                }
                for item in hourly
            ],
        }

    @app.post("/v1/timed-forecasts", response_model=TimedResponse)
    def timed_forecasts(
        points: Annotated[list[TimedPoint], Body(min_length=1, max_length=12)],
        provider: Annotated[TimedForecastProvider, Depends(timed_provider)],
    ) -> dict[str, Any]:
        results = provider.forecast_available(
            tuple(TimedLocation(point.latitude, point.longitude, point.at) for point in points)
        )
        return {
            "provider_id": "open_meteo",
            "results": [
                {
                    "request": wire(point.model_dump()),
                    "status": "available" if result is not None else "unavailable",
                    "forecast": (
                        {key: value for key, value in wire(result).items() if key != "location"}
                        if result is not None
                        else None
                    ),
                }
                for point, result in zip(points, results, strict=True)
            ],
        }

    @app.get("/v1/alerts", response_model=AlertResponse)
    def alerts(
        latitude: LatitudeQuery,
        longitude: LongitudeQuery,
        provider: Annotated[NwsWeatherAlertProvider, Depends(alert_provider)],
    ) -> dict[str, Any]:
        location = WeatherLocation(latitude, longitude, "Requested location", "api")
        active = provider.active_alerts(location)
        return {
            "provider_id": provider.provider_id,
            "coverage": "confirmed" if active else "unknown",
            "alerts": wire(active),
        }

    @app.get("/v1/moon", response_model=MoonResponse)
    def moon(at: IsoInstant | None = None) -> dict[str, Any]:
        try:
            from weatherforge.moon import moon_cycle
        except ModuleNotFoundError as error:
            if error.name != "astronomy":
                raise
            raise HTTPException(
                503, "Install the moon extra to enable lunar calculations"
            ) from error
        try:
            return dict(wire(moon_cycle(at)))
        except ValueError as error:
            raise HTTPException(422, str(error)) from error

    @app.get("/v1/moon/position", response_model=MoonPositionResponse)
    def lunar_position(
        latitude: LatitudeQuery,
        longitude: LongitudeQuery,
        at: IsoInstant | None = None,
        altitude_m: Annotated[float, Query(allow_inf_nan=False)] = 0.0,
        refraction: bool = False,
    ) -> dict[str, Any]:
        try:
            from weatherforge.moon import moon_position
        except ModuleNotFoundError as error:
            if error.name != "astronomy":
                raise
            raise HTTPException(
                503, "Install the moon extra to enable lunar calculations"
            ) from error
        try:
            position = moon_position(
                latitude, longitude, at, altitude_m=altitude_m, refraction=refraction
            )
            return dict(wire(position))
        except ValueError as error:
            raise HTTPException(422, str(error)) from error

    @app.get("/v1/moon/track", response_model=MoonTrackResponse)
    def lunar_track(
        latitude: LatitudeQuery,
        longitude: LongitudeQuery,
        start: IsoInstant | None = None,
        duration_seconds: Annotated[int, Query(ge=1, le=86400)] = 3600,
        step_seconds: Annotated[int, Query(ge=1, le=86400)] = 300,
        altitude_m: Annotated[float, Query(allow_inf_nan=False)] = 0.0,
        refraction: bool = False,
    ) -> dict[str, Any]:
        try:
            from weatherforge.moon import moon_track
        except ModuleNotFoundError as error:
            if error.name != "astronomy":
                raise
            raise HTTPException(
                503, "Install the moon extra to enable lunar calculations"
            ) from error
        try:
            samples = moon_track(
                latitude,
                longitude,
                start,
                duration_seconds=duration_seconds,
                step_seconds=step_seconds,
                altitude_m=altitude_m,
                refraction=refraction,
            )
            return {"samples": wire(samples)}
        except ValueError as error:
            raise HTTPException(422, str(error)) from error

    @app.get("/v1/radar/frames", response_model=RadarResponse)
    def radar_frames(
        source: Annotated[RadarProviderIf, Depends(radar_provider)],
        provider: RadarKind = "rainviewer",
    ) -> dict[str, Any]:
        return {
            "provider_id": source.provider_id,
            "frames": [frame_payload(provider, frame) for frame in source.get_frames()],
        }

    @app.get("/v1/model-layers/{kind}/frame", response_model=FrameResponse)
    def model_frame(
        kind: LayerKind, provider: Annotated[HrrrMapLayerProvider, Depends(layer_provider)]
    ) -> dict[str, Any]:
        return frame_payload(kind, provider.get_frame(kind))

    @app.get(
        "/v1/tiles/{frame_id}/{z}/{x}/{y}.png",
        response_class=Response,
        responses={
            200: {"content": {"image/png": {"schema": {"type": "string", "format": "binary"}}}}
        },
    )
    def tile(
        request: Request, frame_id: str, z: int, x: int, y: int, palette: Palette = "universal"
    ) -> Response:
        with frame_lock:
            registered = frames.get(frame_id)
        if registered is None:
            raise HTTPException(404, "Unknown frame. Refresh the frame list.")
        frame = registered.frame
        if not (0 <= z <= frame.max_zoom and 0 <= x < 2**z and 0 <= y < 2**z):
            raise HTTPException(422, "Tile coordinates are out of range")
        if registered.kind in {"temperature", "wind"} and palette != "universal":
            raise HTTPException(422, "Palettes apply to reflectivity tiles")
        if request.app.state.numeric is None:
            raise HTTPException(503, "Install the radar extra to enable PNG tiles")

        from weatherforge.radar.hrrr_map_layers import render_model_layer
        from weatherforge.radar.radar_palette import RadarPalette

        if registered.kind == "rainviewer":
            png = request.app.state.rainviewer.render(frame, z, x, y, RadarPalette(palette))
        elif registered.kind == "hrrr":
            png = request.app.state.hrrr.render(frame, z, x, y, RadarPalette(palette))
        else:
            png = render_model_layer(frame, request.app.state.numeric, z, x, y)
        etag = '"' + sha256(png).hexdigest() + '"'
        headers = {"Cache-Control": "public, max-age=300", "ETag": etag}
        condition = request.headers.get("if-none-match", "")
        if any(tag.strip().removeprefix("W/") in {"*", etag} for tag in condition.split(",")):
            return Response(status_code=304, headers=headers)
        return Response(bytes(png), media_type="image/png", headers=headers)

    return app


def _error(status: int, detail: str) -> Response:
    from fastapi.responses import JSONResponse

    return JSONResponse({"detail": detail}, status_code=status)

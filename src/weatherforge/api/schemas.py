"""Request validation and weather wire values."""

import math
from dataclasses import asdict, is_dataclass
from datetime import UTC, date, datetime
from enum import Enum
from typing import Annotated, Any, Literal

from pydantic import AwareDatetime, BaseModel, BeforeValidator, Field

from weatherforge.models import MoonPhase, WeatherCondition
from weatherforge.weather_alert import (
    WeatherAlertCertainty,
    WeatherAlertSeverity,
    WeatherAlertUrgency,
)

Latitude = Annotated[float, Field(ge=-90, le=90)]
Longitude = Annotated[float, Field(ge=-180, le=180)]


class Coordinates(BaseModel):
    latitude: Latitude
    longitude: Longitude


class City(Coordinates):
    name: Annotated[str, Field(min_length=1, max_length=120)]


def _iso_instant(value: object) -> datetime:
    if isinstance(value, datetime):
        return value
    if not isinstance(value, str):
        # Pydantic turns ValueError, rather than TypeError, into an input error.
        raise ValueError("Expected an ISO 8601 timestamp with a UTC offset")  # noqa: TRY004
    return datetime.fromisoformat(value)


IsoInstant = Annotated[AwareDatetime, BeforeValidator(_iso_instant)]


class TimedPoint(Coordinates):
    at: IsoInstant


_FRACTIONS = {"precipitation_probability", "relative_humidity", "cloud_cover"}


def wire(value: Any) -> Any:
    """Encode library values using the public JSON field and time conventions."""
    if is_dataclass(value) and not isinstance(value, type):
        return wire(asdict(value))
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, datetime):
        if value.utcoffset() is None:
            raise ValueError("Forecast timestamp has no UTC offset")
        return value.astimezone(UTC).isoformat().replace("+00:00", "Z")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {
            (f"{key}_fraction" if key in _FRACTIONS else key): wire(item)
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [wire(item) for item in value]
    return value


class Source(BaseModel):
    provider_id: str
    display_name: str
    model: str | None


class CurrentConditions(BaseModel):
    temperature_k: float | None
    apparent_temperature_k: float | None
    relative_humidity_fraction: float | None
    condition: WeatherCondition
    precipitation_m: float | None
    rain_m: float | None
    showers_m: float | None
    snowfall_m: float | None
    cloud_cover_fraction: float | None
    pressure_msl_pa: float | None
    surface_pressure_pa: float | None
    wind_speed_m_s: float | None
    wind_direction_deg: float | None
    wind_gust_m_s: float | None


class Hour(BaseModel):
    timestamp: AwareDatetime
    temperature_k: float | None
    apparent_temperature_k: float | None
    precipitation_probability_fraction: float | None
    precipitation_m: float | None
    condition: WeatherCondition
    cloud_cover_fraction: float | None
    wind_speed_m_s: float | None


class Day(BaseModel):
    date: date
    condition: WeatherCondition
    temperature_high_k: float | None
    temperature_low_k: float | None
    sunrise: AwareDatetime | None
    sunset: AwareDatetime | None
    precipitation_probability_fraction: float | None
    wind_speed_max_m_s: float | None


class ForecastResponse(Coordinates):
    location_name: str
    location_source: str
    source: Source
    fetched_at: AwareDatetime
    from_cache: bool
    stale: bool
    current: CurrentConditions
    hourly: list[Hour]
    daily: list[Day]


class CitySeries(BaseModel):
    city: City
    times: list[AwareDatetime]
    temperature_c: list[float | None]
    wind_kmh: list[float | None]
    precipitation_mm: list[float | None]


class CityResponse(BaseModel):
    provider_id: str
    results: list[CitySeries]


class TimedHour(BaseModel):
    valid_at: AwareDatetime
    temperature_c: float | None
    rain_probability_percent: float | None
    wind_kmh: float | None
    condition: WeatherCondition


class TimedResult(BaseModel):
    request: TimedPoint
    status: Literal["available", "unavailable"]
    forecast: TimedHour | None


class TimedResponse(BaseModel):
    provider_id: str
    results: list[TimedResult]


class Alert(BaseModel):
    identifier: str
    event: str
    headline: str
    description: str
    instruction: str | None
    severity: WeatherAlertSeverity
    urgency: WeatherAlertUrgency
    certainty: WeatherAlertCertainty
    effective_at: AwareDatetime
    onset_at: AwareDatetime | None
    expires_at: AwareDatetime | None
    sender: str
    source: str


class AlertResponse(BaseModel):
    provider_id: str
    coverage: Literal["confirmed", "unknown"]
    alerts: list[Alert]


class PhaseEvent(BaseModel):
    phase: MoonPhase
    at: AwareDatetime


class MoonResponse(PhaseEvent):
    waxing: bool
    illuminated_fraction: float
    upcoming: list[PhaseEvent]


class DirectionENUResponse(BaseModel):
    east: float
    north: float
    up: float


class MoonPositionResponse(Coordinates, PhaseEvent):
    altitude_m: float
    azimuth_deg: float
    elevation_deg: float
    direction_enu: DirectionENUResponse
    refraction: bool
    illuminated_fraction: float


class MoonTrackResponse(BaseModel):
    samples: list[MoonPositionResponse]


class FrameResponse(BaseModel):
    id: str
    kind: Literal["rainviewer", "hrrr", "temperature", "wind"]
    valid_at: AwareDatetime
    max_zoom: int
    tile_url: str


class RadarResponse(BaseModel):
    provider_id: str
    frames: list[FrameResponse]

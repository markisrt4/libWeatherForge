"""! @brief Offline lunar phases, illumination, and topocentric pointing."""

import math
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import astronomy

from weatherforge.models import MoonPhase

__all__ = [
    "DirectionENU",
    "MoonCycle",
    "MoonPhase",
    "MoonPhaseEvent",
    "MoonPosition",
    "moon_cycle",
    "moon_position",
    "moon_track",
]


@dataclass(frozen=True, slots=True)
class MoonPhaseEvent:
    """! @brief A principal lunar phase and its predicted UTC time."""

    phase: MoonPhase
    at: datetime


@dataclass(frozen=True, slots=True)
class MoonCycle:
    """! @brief The Moon's phase and illuminated fraction at a UTC instant."""

    at: datetime
    phase: MoonPhase
    waxing: bool
    illuminated_fraction: float
    upcoming: tuple[MoonPhaseEvent, ...]


@dataclass(frozen=True, slots=True)
class DirectionENU:
    """! @brief Dimensionless unit vector in the local east, north, and up frame."""

    east: float
    north: float
    up: float


@dataclass(frozen=True, slots=True)
class MoonPosition:
    """! @brief Direction to the Moon's center as seen from the specified observer."""

    at: datetime
    latitude: float
    longitude: float
    altitude_m: float
    azimuth_deg: float
    elevation_deg: float
    direction_enu: DirectionENU
    refraction: bool
    phase: MoonPhase
    illuminated_fraction: float


_PHASES = tuple(MoonPhase)
_PRINCIPAL_PHASES = _PHASES[::2]


def _observation_time(at: datetime | None) -> tuple[datetime, astronomy.Time]:
    if at is None:
        at = datetime.now(UTC)
    elif at.utcoffset() is None:
        raise ValueError("Moon cycle time must include a UTC offset")
    try:
        at = at.astimezone(UTC)
    except OverflowError as error:
        raise ValueError("Moon cycle date must be between 1900 and 2099 UTC") from error
    if not 1900 <= at.year <= 2099:
        raise ValueError("Moon cycle date must be between 1900 and 2099 UTC")

    return at, astronomy.Time.Make(
        at.year, at.month, at.day, at.hour, at.minute, at.second + at.microsecond / 1_000_000
    )


def _lunar_state(instant: astronomy.Time) -> tuple[MoonPhase, bool, float]:
    angle = astronomy.MoonPhase(instant)
    phase = _PHASES[int((angle + 22.5) // 45) % 8]
    illumination = astronomy.Illumination(astronomy.Body.Moon, instant)
    return phase, angle < 180, float(illumination.phase_fraction)


def moon_cycle(at: datetime | None = None) -> MoonCycle:
    """! @brief Calculate the lunar phase and the next four principal events.

    @param at Offset-aware instant, defaulting to current UTC time.
    @return Geocentric lunar conditions and subsequent phase events in UTC.
    @exception ValueError If the observation time has no UTC offset or is outside the supported
        range.
    """
    at, instant = _observation_time(at)
    phase, waxing, illuminated_fraction = _lunar_state(instant)

    # Start just before the requested time so an event rounded up to a whole
    # second remains discoverable until that reported second has passed.
    quarter = astronomy.SearchMoonQuarter(instant.AddDays(-1 / 86400))
    upcoming: list[MoonPhaseEvent] = []
    while len(upcoming) < 4:
        utc: datetime = quarter.time.Utc().replace(tzinfo=UTC)
        event_at = (utc + timedelta(microseconds=500_000)).replace(microsecond=0)
        if event_at > at:
            upcoming.append(MoonPhaseEvent(_PRINCIPAL_PHASES[quarter.quarter], event_at))
        if len(upcoming) < 4:
            quarter = astronomy.NextMoonQuarter(quarter)

    return MoonCycle(at, phase, waxing, illuminated_fraction, tuple(upcoming))


def moon_position(
    latitude: float,
    longitude: float,
    at: datetime | None = None,
    *,
    altitude_m: float = 0.0,
    refraction: bool = False,
) -> MoonPosition:
    """! @brief Calculate the Moon's apparent direction from a geographic location.

    @param latitude Latitude in degrees north.
    @param longitude Longitude in degrees east.
    @param at Offset-aware instant, defaulting to current UTC time.
    @param altitude_m Observer altitude in meters above sea level.
    @param refraction Apply a standard atmosphere correction to the direction.
    @return Azimuth clockwise from true north, elevation above the local
        horizontal plane, an equivalent ENU unit vector, and lunar phase.
    @exception ValueError If the coordinates, altitude, or observation time are invalid.
    """
    if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
        raise ValueError("Moon position coordinates are out of range")
    if not math.isfinite(altitude_m):
        raise ValueError("Observer altitude must be finite")
    at, instant = _observation_time(at)
    observer = astronomy.Observer(latitude, longitude, altitude_m)
    equatorial = astronomy.Equator(
        astronomy.Body.Moon, instant, observer, ofdate=True, aberration=True
    )
    correction = astronomy.Refraction.Normal if refraction else astronomy.Refraction.Airless
    horizontal = astronomy.Horizon(instant, observer, equatorial.ra, equatorial.dec, correction)
    azimuth_deg = float(horizontal.azimuth) % 360
    elevation_deg = float(horizontal.altitude)
    azimuth = math.radians(azimuth_deg)
    elevation = math.radians(elevation_deg)
    horizontal_length = math.cos(elevation)
    direction = DirectionENU(
        east=horizontal_length * math.sin(azimuth),
        north=horizontal_length * math.cos(azimuth),
        up=math.sin(elevation),
    )
    phase, _, illuminated_fraction = _lunar_state(instant)
    return MoonPosition(
        at,
        latitude,
        longitude,
        altitude_m,
        azimuth_deg,
        elevation_deg,
        direction,
        refraction,
        phase,
        illuminated_fraction,
    )


def moon_track(
    latitude: float,
    longitude: float,
    start: datetime | None = None,
    *,
    duration_seconds: int = 3600,
    step_seconds: int = 300,
    altitude_m: float = 0.0,
    refraction: bool = False,
) -> tuple[MoonPosition, ...]:
    """! @brief Sample the Moon's pointing direction over a time interval.

    @param latitude Latitude in degrees north.
    @param longitude Longitude in degrees east.
    @param start Offset-aware start time, defaulting to current UTC time.
    @param duration_seconds Track duration, from 1 to 86,400 seconds.
    @param step_seconds Sample interval, from 1 to 86,400 seconds.
    @param altitude_m Observer altitude in meters above sea level.
    @param refraction Apply standard atmospheric refraction.
    @return Up to 361 chronological positions including both endpoints.
    @exception ValueError If the sampling limits, observer, or observation times are invalid.
    """
    if not 1 <= duration_seconds <= 86400:
        raise ValueError("Track duration must be between 1 and 86400 seconds")
    if not 1 <= step_seconds <= 86400:
        raise ValueError("Track step must be between 1 and 86400 seconds")
    if (duration_seconds + step_seconds - 1) // step_seconds + 1 > 361:
        raise ValueError("A Moon track can contain at most 361 positions")

    start, _ = _observation_time(start)
    end = start + timedelta(seconds=duration_seconds)
    _observation_time(end)
    return tuple(
        moon_position(
            latitude,
            longitude,
            start + timedelta(seconds=offset),
            altitude_m=altitude_m,
            refraction=refraction,
        )
        for offset in (*range(0, duration_seconds, step_seconds), duration_seconds)
    )

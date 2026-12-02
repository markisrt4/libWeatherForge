"""Offline geocentric moon phases and illumination."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import astronomy

from weatherforge.models import MoonPhase

__all__ = ["MoonCycle", "MoonPhase", "MoonPhaseEvent", "moon_cycle"]


@dataclass(frozen=True, slots=True)
class MoonPhaseEvent:
    """A principal lunar phase and its predicted UTC time."""

    phase: MoonPhase
    at: datetime


@dataclass(frozen=True, slots=True)
class MoonCycle:
    """The Moon's phase and illuminated fraction at a UTC instant."""

    at: datetime
    phase: MoonPhase
    waxing: bool
    illuminated_fraction: float
    upcoming: tuple[MoonPhaseEvent, ...]


_PHASES = tuple(MoonPhase)
_PRINCIPAL_PHASES = _PHASES[::2]


def moon_cycle(at: datetime | None = None) -> MoonCycle:
    """Calculate the lunar phase and the next four principal events.

    @param at Offset-aware instant, defaulting to current UTC time.
    @return Geocentric lunar conditions and subsequent phase events in UTC.
    """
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

    instant = astronomy.Time.Make(
        at.year, at.month, at.day, at.hour, at.minute, at.second + at.microsecond / 1_000_000
    )
    angle = astronomy.MoonPhase(instant)
    phase = _PHASES[int((angle + 22.5) // 45) % 8]
    illumination = astronomy.Illumination(astronomy.Body.Moon, instant)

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

    return MoonCycle(at, phase, angle < 180, float(illumination.phase_fraction), tuple(upcoming))

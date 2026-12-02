"""Check offline lunar calculations against published phase times."""

from datetime import UTC, datetime, timedelta, timezone
from math import atan2, degrees, hypot

import pytest

pytest.importorskip("astronomy")

from weatherforge.moon import MoonPhase, moon_cycle, moon_position, moon_track


def test_principal_phases_match_us_naval_observatory() -> None:
    # USNO publishes these UTC times to the minute.
    # https://aa.usno.navy.mil/api/moon/phases/year?year=2024
    expected = (
        (MoonPhase.NEW_MOON, datetime(2024, 4, 8, 18, 21, tzinfo=UTC)),
        (MoonPhase.FIRST_QUARTER, datetime(2024, 4, 15, 19, 13, tzinfo=UTC)),
        (MoonPhase.FULL_MOON, datetime(2024, 4, 23, 23, 49, tzinfo=UTC)),
        (MoonPhase.LAST_QUARTER, datetime(2024, 5, 1, 11, 27, tzinfo=UTC)),
    )
    cycle = moon_cycle(datetime(2024, 4, 5, tzinfo=UTC))
    for actual, (phase, at) in zip(cycle.upcoming, expected, strict=True):
        assert actual.phase is phase
        assert actual.at.tzinfo is UTC
        assert abs(actual.at - at) < timedelta(minutes=1)


def test_new_and_full_moon_illumination() -> None:
    new = moon_cycle(datetime(2024, 4, 8, 18, 21, tzinfo=UTC))
    full = moon_cycle(datetime(2024, 4, 23, 23, 49, tzinfo=UTC))
    assert new.phase is MoonPhase.NEW_MOON
    assert 0 <= new.illuminated_fraction < 0.01
    assert full.phase is MoonPhase.FULL_MOON
    assert 0.99 < full.illuminated_fraction <= 1


def test_waxing_and_waning_octants() -> None:
    waxing = moon_cycle(datetime(2024, 4, 12, tzinfo=UTC))
    waning = moon_cycle(datetime(2024, 5, 4, tzinfo=UTC))
    assert waxing.phase is MoonPhase.WAXING_CRESCENT and waxing.waxing
    assert waning.phase is MoonPhase.WANING_CRESCENT and not waning.waxing


def test_upcoming_events_are_strictly_future_at_reported_boundaries() -> None:
    upcoming = moon_cycle(datetime(2024, 4, 5, tzinfo=UTC)).upcoming
    for event in upcoming:
        assert moon_cycle(event.at - timedelta(microseconds=1)).upcoming[0] == event
        subsequent = moon_cycle(event.at).upcoming
        assert subsequent[0].at > event.at
        assert list(subsequent) == sorted(subsequent, key=lambda item: item.at)


def test_equivalent_utc_offsets_produce_same_cycle() -> None:
    utc = datetime(2024, 4, 8, 18, 21, tzinfo=UTC)
    local = utc.astimezone(timezone(timedelta(hours=-4)))
    assert moon_cycle(local) == moon_cycle(utc)
    assert moon_cycle(local).at.tzinfo is UTC


@pytest.mark.parametrize(
    "at",
    [datetime(2024, 4, 8), datetime(1899, 12, 31, tzinfo=UTC), datetime(2100, 1, 1, tzinfo=UTC)],
)
def test_rejects_naive_times_and_unsupported_dates(at: datetime) -> None:
    with pytest.raises(ValueError):
        moon_cycle(at)


@pytest.mark.parametrize(
    ("latitude", "longitude", "altitude_m", "at", "azimuth", "elevation"),
    [
        (42.33, -83.05, 0, datetime(2024, 4, 8, 18, 21, tzinfo=UTC), 200.3853, 53.4142),
        (-33.87, 151.21, 58, datetime(2024, 4, 23, 23, 49, tzinfo=UTC), 216.1020, -34.3037),
    ],
)
def test_airless_position_against_pyephem_reference(
    latitude: float,
    longitude: float,
    altitude_m: float,
    at: datetime,
    azimuth: float,
    elevation: float,
) -> None:
    # Independent PyEphem 4.2.1 observer with pressure=0.
    position = moon_position(latitude, longitude, at, altitude_m=altitude_m)
    assert position.azimuth_deg == pytest.approx(azimuth, abs=0.01)
    assert position.elevation_deg == pytest.approx(elevation, abs=0.01)
    direction = position.direction_enu
    assert hypot(direction.east, direction.north, direction.up) == pytest.approx(1.0)
    assert degrees(atan2(direction.east, direction.north)) % 360 == pytest.approx(azimuth, abs=0.01)
    assert degrees(atan2(direction.up, hypot(direction.east, direction.north))) == pytest.approx(
        elevation, abs=0.01
    )
    assert (direction.up > 0) == (elevation > 0)
    cycle = moon_cycle(at)
    assert position.phase == cycle.phase
    assert position.illuminated_fraction == cycle.illuminated_fraction


def test_position_refraction_and_equivalent_offsets() -> None:
    at = datetime(2024, 4, 8, 11, 24, tzinfo=UTC)
    local = at.astimezone(timezone(timedelta(hours=-4)))
    geometric = moon_position(42.33, -83.05, at)
    apparent = moon_position(42.33, -83.05, local, refraction=True)
    assert moon_position(42.33, -83.05, local) == geometric
    assert apparent.at == at
    assert not geometric.refraction and apparent.refraction
    assert apparent.elevation_deg > geometric.elevation_deg
    assert apparent.direction_enu.up > geometric.direction_enu.up


@pytest.mark.parametrize(
    ("latitude", "longitude", "altitude_m"),
    [(91, 0, 0), (0, -181, 0), (float("nan"), 0, 0), (0, 0, float("inf"))],
)
def test_position_rejects_invalid_observer(
    latitude: float, longitude: float, altitude_m: float
) -> None:
    with pytest.raises(ValueError):
        moon_position(latitude, longitude, altitude_m=altitude_m)


def test_track_preserves_endpoints_and_samples_the_same_pointing_model() -> None:
    start = datetime(2024, 4, 8, 14, 21, tzinfo=timezone(timedelta(hours=-4)))
    samples = moon_track(
        42.33, -83.05, start, duration_seconds=650, step_seconds=300, refraction=True
    )
    expected = [start.astimezone(UTC) + timedelta(seconds=offset) for offset in (0, 300, 600, 650)]
    assert [sample.at for sample in samples] == expected
    assert samples[0] == moon_position(42.33, -83.05, start, refraction=True)
    assert samples[0].direction_enu != samples[-1].direction_enu
    assert all(sample.refraction for sample in samples)
    assert len(moon_track(42.33, -83.05, start, duration_seconds=60)) == 2


@pytest.mark.parametrize(("duration", "step"), [(0, 1), (86401, 300), (3600, 0), (361, 1)])
def test_track_rejects_invalid_windows_and_oversized_results(duration: int, step: int) -> None:
    with pytest.raises(ValueError):
        moon_track(42.33, -83.05, duration_seconds=duration, step_seconds=step)


def test_track_end_must_be_in_range() -> None:
    with pytest.raises(ValueError, match="1900 and 2099"):
        moon_track(42.33, -83.05, datetime(2099, 12, 31, 23, 59, tzinfo=UTC))

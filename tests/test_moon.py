"""Check offline lunar calculations against published phase times."""

from datetime import UTC, datetime, timedelta, timezone

import pytest

pytest.importorskip("astronomy")

from weatherforge.moon import MoonPhase, moon_cycle  # noqa: E402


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

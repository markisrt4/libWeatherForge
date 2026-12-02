# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""NOAA index parsing and complete-run selection."""

from unittest.mock import Mock
from urllib.parse import parse_qs, urlparse

import pytest
import requests

from weatherforge.providers.hrrr_radar import HrrrRadarProvider, reflectivity_range

NOW = 1790945700  # 2026-10-02 12:55 UTC
HOUR = NOW // 3600 * 3600
RUN = "2026100212"


def _index(run=RUN):
    return f"1:0:d={run}:REFC:entire atmosphere:1 hour fcst:\n2:500:d={run}:TMP:2 m above ground:1 hour fcst:\n"


def _response(index=None, status=200):
    response = Mock(status_code=status, text=_index() if index is None else index)
    return response


def _provider():
    session = Mock()
    session.get.return_value = _response()
    return HrrrRadarProvider(session=session, clock=lambda: NOW), session


def test_index_selects_only_reflectivity_and_not_the_whole_grib() -> None:
    assert reflectivity_range(_index(), RUN) == (0, 499)
    assert reflectivity_range(f"1:700:d={RUN}:REFC:entire atmosphere:1 hour fcst:\n", RUN) == (
        700,
        None,
    )


@pytest.mark.parametrize(
    "index",
    [
        f"1:0:d={RUN}:TMP:2 m above ground:1 hour fcst:\n",
        _index("2026100211"),
        f"1:500:d={RUN}:REFC:entire atmosphere:1 hour fcst:\n2:400:d={RUN}:TMP:surface:1 hour fcst:\n",
    ],
)
def test_wrong_field_run_or_offsets_are_rejected(index):
    with pytest.raises(ValueError):
        reflectivity_range(index, RUN)


def test_provider_returns_six_future_hours_from_one_run() -> None:
    provider, session = _provider()
    frames = provider.get_frames()
    assert [frame.timestamp for frame in frames] == [HOUR + step * 3600 for step in range(1, 7)]
    assert session.get.call_count == 6
    assert session.get.call_args.args[0].endswith("/hrrr.t12z.wrfsfcf06.grib2.idx")
    assert all(frame.tile_url.startswith(f"orc-hrrr://{RUN}/") for frame in frames)
    assert parse_qs(urlparse(frames[0].tile_url).query)["end"] == ["499"]


def test_partial_latest_run_falls_back_as_a_whole() -> None:
    provider, session = _provider()
    session.get.side_effect = [
        _response(),
        _response(status=404),
        *[_response(_index("2026100211")) for _ in range(6)],
    ]
    frames = provider.get_frames()
    assert all(frame.tile_url.startswith("orc-hrrr://2026100211/") for frame in frames)
    assert "/f02/" in frames[0].tile_url
    assert "/f07/" in frames[-1].tile_url


def test_no_model_data_is_reported_without_inventing_frames() -> None:
    provider, session = _provider()
    session.get.return_value = _response(status=404)
    with pytest.raises(RuntimeError, match="no complete recent run"):
        provider.get_frames()
    assert session.get.call_count == 5


def test_network_failure_is_not_treated_as_no_precipitation() -> None:
    provider, session = _provider()
    session.get.return_value.raise_for_status.side_effect = requests.HTTPError("403")
    with pytest.raises(requests.HTTPError):
        provider.get_frames()

# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Discover composite-reflectivity fields in NOAA's public HRRR GRIB2 archive."""

from collections.abc import Callable
from datetime import UTC, datetime
from time import time
from urllib.parse import quote

import requests

from weatherforge.radar_provider_if import RadarFrame, RadarProviderIf


def reflectivity_range(index: str, run: str) -> tuple[int, int | None]:
    """! @brief Find the REFC entire-atmosphere message and its inclusive byte range.

    @param index Text of the GRIB2 index corresponding to the forecast file.
    @param run Model run identifier in UTC as YYYYMMDDHH.
    @return Inclusive byte offsets, using None for an open-ended final message.
    @exception ValueError If offsets are invalid or the reflectivity field is ambiguous or missing.
    """
    records = []
    for line in index.splitlines():
        parts = line.split(":")
        if len(parts) >= 6:
            try:
                offset = int(parts[1])
            except ValueError:
                continue
            records.append((offset, parts))
    if any(offset < 0 for offset, _ in records) or any(
        records[i][0] >= records[i + 1][0] for i in range(len(records) - 1)
    ):
        raise ValueError("NOAA HRRR index contains invalid byte offsets")
    matches = [
        i
        for i, (_, parts) in enumerate(records)
        if parts[2] == f"d={run}"
        and parts[3] == "REFC"
        and parts[4].startswith("entire atmosphere")
    ]
    if len(matches) != 1:
        raise ValueError("NOAA HRRR index does not identify one composite-reflectivity field")
    i = matches[0]
    return records[i][0], records[i + 1][0] - 1 if i + 1 < len(records) else None


class HrrrRadarProvider(RadarProviderIf):
    """! @brief Select a complete HRRR run with six upcoming hourly CONUS forecasts."""

    ARCHIVE = "https://noaa-hrrr-bdp-pds.s3.amazonaws.com"

    def __init__(
        self,
        *,
        session: requests.Session | None = None,
        timeout_seconds: float = 20.0,
        clock: Callable[[], float] = time,
    ) -> None:
        """! @brief Configure discovery of upcoming HRRR composite-reflectivity forecasts.

        @param self HRRR reflectivity forecast adapter.
        @param session Optional caller-owned HTTP session. A new session is owned by the provider.
        @param timeout_seconds Requests timeout for each archive index request, in seconds.
        @param clock Callable returning Unix seconds used to select candidate model runs.
        """
        self._owns_session = session is None
        self._session = session if session is not None else requests.Session()
        self._timeout = timeout_seconds
        self._clock = clock

    def close(self) -> None:
        """! @brief Close the HTTP session created by this provider.

        @param self HRRR reflectivity forecast adapter.
        """
        if self._owns_session:
            self._session.close()

    @property
    def provider_id(self) -> str:
        """! @brief Identify the NOAA HRRR forecast radar adapter.

        @param self HRRR reflectivity forecast adapter.
        @return Stable provider key hrrr.
        """
        return "hrrr"

    def get_frames(self) -> tuple[RadarFrame, ...]:
        """! @brief Discover model fields without downloading or rendering tiles.

        If an index is missing, try an older run as a unit so all six frames share a run.

        @param self HRRR reflectivity forecast adapter.
        @return Six CONUS reflectivity frames for the next UTC hours, ordered by valid time.
        @exception RuntimeError If no recent run contains the entire six-hour window.
        @exception ValueError If an available index has invalid or ambiguous field records.
        @exception requests.RequestException If archive access fails for a reason other than a
            missing index.
        """
        now = int(self._clock())
        current_hour = now // 3600 * 3600
        # Fall back as a whole rather than mixing different model runs.
        for age in range(5):
            run_time = current_hour - age * 3600
            run_date = datetime.fromtimestamp(run_time, UTC)
            run = run_date.strftime("%Y%m%d%H")
            frames = []
            for step in range(1, 7):
                valid = current_hour + step * 3600
                lead = (valid - run_time) // 3600
                url = (
                    f"{self.ARCHIVE}/hrrr.{run_date:%Y%m%d}/conus/"
                    f"hrrr.t{run_date:%H}z.wrfsfcf{lead:02d}.grib2"
                )
                response = self._session.get(url + ".idx", timeout=self._timeout)
                try:
                    if response.status_code == 404:
                        break
                    response.raise_for_status()
                    start, end = reflectivity_range(response.text, run)
                finally:
                    response.close()
                frames.append(
                    RadarFrame(
                        timestamp=valid,
                        tile_url=(
                            f"orc-hrrr://{run}/f{lead:02d}/{{z}}/{{x}}/{{y}}.tiff"
                            f"?url={quote(url, safe='')}&start={start}&end={'' if end is None else end}"
                        ),
                        max_zoom=9,
                    )
                )
            if len(frames) == 6:
                return tuple(frames)
        raise RuntimeError("NOAA HRRR has no complete recent run for the next six forecast hours")

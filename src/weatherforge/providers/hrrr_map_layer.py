# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Discover HRRR temperature and wind-speed fields."""

from collections.abc import Callable
from datetime import UTC, datetime
from itertools import pairwise
from time import time
from urllib.parse import quote

import requests

from weatherforge.map_layer_provider_if import MapLayerProviderIf
from weatherforge.providers.hrrr_radar import HrrrRadarProvider
from weatherforge.radar_provider_if import RadarFrame


def field_range(index: str, run: str, element: str, level: str) -> tuple[int, int | None]:
    """! @brief Find exactly one selected HRRR field and its bounded GRIB message range.

    @param index Text of the GRIB2 index corresponding to the forecast file.
    @param run Model run identifier in UTC as YYYYMMDDHH.
    @param element GRIB variable mnemonic, such as TMP.
    @param level Exact GRIB level description.
    @return Inclusive byte offsets, using None for an open-ended final message.
    @exception ValueError If offsets are invalid or the field matches zero or multiple records.
    """
    records = []
    for line in index.splitlines():
        parts = line.split(":")
        if len(parts) >= 6:
            try:
                records.append((int(parts[1]), parts))
            except ValueError:
                continue
    if any(offset < 0 for offset, _ in records) or any(a[0] >= b[0] for a, b in pairwise(records)):
        raise ValueError("HRRR index contains invalid byte offsets")
    matches = [
        i
        for i, (_, parts) in enumerate(records)
        if parts[2] == f"d={run}" and parts[3] == element and parts[4] == level
    ]
    if len(matches) != 1:
        raise ValueError(f"HRRR index does not identify one {element} {level} field")
    i = matches[0]
    return records[i][0], records[i + 1][0] - 1 if i + 1 < len(records) else None


class HrrrMapLayerProvider(MapLayerProviderIf):
    """! @brief Select the nearest future hour from a recent CONUS HRRR run."""

    def __init__(
        self, session: requests.Session | None = None, clock: Callable[[], float] = time
    ) -> None:
        """! @brief Configure discovery of NOAA HRRR temperature and wind fields.

        @param self HRRR map layer adapter.
        @param session Optional caller-owned HTTP session. A new session is owned by the provider.
        @param clock Callable returning Unix seconds used to pick the next forecast hour.
        """
        self._owns_session = session is None
        self._session = session if session is not None else requests.Session()
        self._clock = clock

    def close(self) -> None:
        """! @brief Close the internally created session after callers finish using the provider.

        @param self HRRR map layer adapter.
        """
        if self._owns_session:
            self._session.close()

    def get_frame(self, kind: str) -> RadarFrame:
        """! @brief Find a temperature or wind frame valid at the next UTC hour.

        Missing index files trigger a search of older CONUS runs. Wind references
        contain both components so the renderer can calculate speed.

        @param self HRRR map layer adapter.
        @param kind Layer to discover, either temperature or wind.
        @return Timestamped frame with the selected GRIB byte ranges and a maximum zoom of 9.
        @exception ValueError If the layer is unsupported or the GRIB index fields are invalid.
        @exception RuntimeError If no recent run supplies the next-hour forecast.
        @exception requests.RequestException If archive access fails for a reason other than a
            missing index.
        """
        if kind not in {"temperature", "wind"}:
            raise ValueError("Unsupported HRRR map layer")
        hour = int(self._clock()) // 3600 * 3600
        valid = hour + 3600
        for age in range(5):
            run_time = hour - age * 3600
            date = datetime.fromtimestamp(run_time, UTC)
            run = date.strftime("%Y%m%d%H")
            lead = (valid - run_time) // 3600
            url = (
                f"{HrrrRadarProvider.ARCHIVE}/hrrr.{date:%Y%m%d}/conus/"
                f"hrrr.t{date:%H}z.wrfsfcf{lead:02d}.grib2"
            )
            response = self._session.get(url + ".idx", timeout=20)
            try:
                if response.status_code == 404:
                    continue
                response.raise_for_status()
                index = response.text
            finally:
                response.close()

            def template(
                element: str,
                level: str,
                index: str = index,
                run: str = run,
                lead: int = lead,
                url: str = url,
            ) -> str:
                start, end = field_range(index, run, element, level)
                return (
                    f"orc-hrrr-layer://{run}/f{lead:02d}/{{z}}/{{x}}/{{y}}.tiff"
                    f"?url={quote(url, safe='')}&start={start}&end={'' if end is None else end}&element={element}"
                )

            if kind == "temperature":
                field = template("TMP", "2 m above ground")
            else:
                field = template("UGRD", "10 m above ground")
                secondary = template("VGRD", "10 m above ground")
                field += "&secondary=" + quote(secondary, safe="")
            return RadarFrame(valid, field + f"&kind={kind}", max_zoom=9)
        raise RuntimeError("NOAA HRRR has no recent forecast for this map layer")

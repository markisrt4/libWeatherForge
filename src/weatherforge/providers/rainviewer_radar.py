# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief RainViewer implementation of the weather-radar provider contract."""

from __future__ import annotations

import requests

from weatherforge.radar_provider_if import RadarFrame, RadarProviderIf


class RainViewerRadarProvider(RadarProviderIf):
    """! @brief Discover recent RainViewer radar frames and their XYZ tile templates."""

    URL = "https://api.rainviewer.com/public/weather-maps.json"

    def __init__(
        self,
        *,
        timeout_seconds: float = 10.0,
        session: requests.Session | None = None,
        tile_size: int = 256,
    ) -> None:
        """! @brief Configure requests for the RainViewer public radar catalog.

        @param self RainViewer radar catalog adapter.
        @param timeout_seconds Requests timeout for a catalog query, in seconds.
        @param session Optional caller-owned HTTP session. A new session is owned by the provider.
        @param tile_size Requested square PNG tile dimension in pixels, either 256 or 512.
        @exception ValueError If the requested tile dimension is unsupported.
        """
        if tile_size not in (256, 512):
            raise ValueError("RainViewer tile size must be 256 or 512")
        self._timeout_seconds = timeout_seconds
        self._owns_session = session is None
        self._session = session if session is not None else requests.Session()
        self._tile_size = tile_size

    def close(self) -> None:
        """! @brief Close the HTTP session created by this provider.

        @param self RainViewer radar catalog adapter.
        """
        if self._owns_session:
            self._session.close()

    @property
    def provider_id(self) -> str:
        """! @brief Identify the RainViewer observed-radar adapter.

        @param self RainViewer radar catalog adapter.
        @return Stable provider key rainviewer.
        """
        return "rainviewer"

    def get_frames(self) -> tuple[RadarFrame, ...]:
        """! @brief Discover usable past radar frames from the RainViewer public catalog.

        @param self RainViewer radar catalog adapter.
        @return Frames ordered oldest to newest, with UTC Unix timestamps and XYZ URL templates.
        @exception ValueError If metadata is invalid or contains no usable past frames.
        @exception requests.RequestException If the catalog request fails.
        """
        response = self._session.get(self.URL, timeout=self._timeout_seconds)
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict):
            raise ValueError("RainViewer returned invalid radar metadata")  # noqa: TRY004 — Invalid upstream data

        host = payload.get("host")
        radar = payload.get("radar")
        past = radar.get("past") if isinstance(radar, dict) else None
        if not isinstance(host, str) or not host or not isinstance(past, list):
            raise ValueError("RainViewer returned incomplete radar metadata")

        frames: list[RadarFrame] = []
        for item in past:
            if not isinstance(item, dict):
                continue
            timestamp = item.get("time")
            path = item.get("path")
            if not isinstance(timestamp, int) or not isinstance(path, str) or not path:
                continue
            frames.append(
                RadarFrame(
                    timestamp=timestamp,
                    tile_url=(
                        f"{host.rstrip('/')}/{path.lstrip('/')}/{self._tile_size}"
                        "/{z}/{x}/{y}/2/1_0.png"
                    ),
                    max_zoom=7,
                )
            )

        frames.sort(key=lambda frame: frame.timestamp)
        if not frames:
            raise ValueError("RainViewer returned no usable radar frames")
        return tuple(frames)

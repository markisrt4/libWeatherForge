# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Provider-independent weather-radar contract."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RadarFrame:
    """! @brief One timestamped radar raster frame.

    timestamp is the frame's valid time in Unix seconds. tile_url is a provider tile
    template or rendering reference and max_zoom is the largest supported XYZ zoom.
    """

    timestamp: int
    tile_url: str
    max_zoom: int = 22


class RadarProviderIf(ABC):
    """! @brief Discover radar frames without exposing provider transport details."""

    @property
    @abstractmethod
    def provider_id(self) -> str:
        """! @brief Return the stable provider identifier.

        @param self Radar catalog adapter.
        @return Stable identifier for this radar provider.
        """

    @abstractmethod
    def get_frames(self) -> tuple[RadarFrame, ...]:
        """! @brief Return available radar frames ordered oldest to newest.

        @param self Radar catalog adapter.
        @return Available frames ordered by increasing timestamp.
        """

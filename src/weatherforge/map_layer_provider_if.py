"""! @brief Provider-independent interface for weather map layers."""

from abc import ABC, abstractmethod

from weatherforge.radar_provider_if import RadarFrame


class MapLayerProviderIf(ABC):
    """! @brief Discover a timestamped frame for a weather map layer."""

    @abstractmethod
    def get_frame(self, kind: str) -> RadarFrame:
        """! @brief Return the next available frame for the requested layer.

        @param self Weather map layer adapter.
        @param kind Layer such as temperature or wind.
        @return Timestamped frame reference for rendering.
        """

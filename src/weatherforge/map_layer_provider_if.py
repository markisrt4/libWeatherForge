"""Provider-independent interface for weather map layers."""

from abc import ABC, abstractmethod

from weatherforge.radar_provider_if import RadarFrame


class MapLayerProviderIf(ABC):
    """Discover a timestamped frame for a weather map layer."""

    @abstractmethod
    def get_frame(self, kind: str) -> RadarFrame:
        """Return the next available frame for the requested layer.

        @param kind Layer such as temperature or wind.
        @return Timestamped frame reference for rendering.
        """

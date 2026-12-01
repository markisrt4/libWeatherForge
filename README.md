# libWeatherForge
Weather &amp; Moon Phase Library with REST API

libWeatherForge is a new project for a standalone Python weather library with an optional HTTP API.

The planned library brings together OpenRoadCode’s weather providers and models for current conditions, forecasts, city and route weather, alerts, and radar. Moon calculations will include phase, illuminated fraction, and upcoming principal phases.

The first implementation provides current conditions and hourly and daily
point forecasts from Open-Meteo. The API, moon calculations, and other
providers are planned.

```python
from weatherforge import WeatherLocation
from weatherforge.providers.open_meteo import OpenMeteoWeatherProvider

provider = OpenMeteoWeatherProvider()
try:
    forecast = provider.refresh(WeatherLocation(42.8028, -83.0127, "Romeo", "example"))
    print(forecast.current.temperature_k)
finally:
    provider.close()
```

The provider retains Open-Meteo's local forecast times. Numeric fields use
SI units or dimensionless ratios.

See the [architecture proposal](docs/architecture.md) for the package layout,
API and moon-phase contracts, OpenRoadCode migration, and Forge CI integration.

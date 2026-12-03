# libWeatherForge
libWeatherForge is a standalone Python weather and moon phase library
with an optional REST API. Its weather providers were extracted from
OpenRoadCode.

The library provides current conditions, hourly and daily point forecasts,
city weather in batches, and hourly forecasts selected by coordinates and time from
Open-Meteo. The optional [REST API](docs/api.md) exposes forecasts, alerts,
moon cycles, and map tiles over HTTP.

Install the `moon` extra to use `weatherforge.moon.moon_cycle()`. It runs
offline and returns the current phase, waxing state, illuminated fraction,
and the next four principal phases in UTC. Pass an offset-aware datetime
to look up a specific instant.

`weatherforge.moon.moon_position(latitude, longitude, at)` uses the same
extra to compute where to point from an observer's location. It returns true
azimuth, elevation, and an east–north–up unit vector. Both calculations
are available through the [REST API](docs/api.md). Use `moon_track()` to
sample the pointing direction over a time interval.

The [NWS active-alert provider](src/weatherforge/providers/nws_weather_alert.py)
returns normalized alerts for a coordinate through `WeatherAlertProviderIf`.
Clients can supply their own identifying `user_agent` for NWS requests. The
provider uses the existing Requests dependency.

Radar frame discovery uses `RadarProviderIf`. RainViewer returns recent
frames with XYZ tile URLs. `RainViewerTileSource` fetches and caches their PNGs
and can render them in the Classic palette. NOAA HRRR returns the next six hourly CONUS
reflectivity forecasts from one complete model run. HRRR frame references
identify GRIB2 fields for `HrrrTileSource` and `HrrrTileRenderer`. The
renderer returns cached Web Mercator PNG tiles in Universal or Classic
colors. Use `reflectivity_summary` on the numeric tile for covered-pixel and
visible-reflectivity counts. Frame discovery uses Requests.

`HrrrMapLayerProvider` discovers NOAA's next hourly temperature and wind
layers. `render_model_layer` uses the same HRRR field cache and GDAL tile
source to render temperature in Celsius and wind speed in meters per second.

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

Use `weatherforge.city.CityWeatherProvider` with named `WeatherCity` locations
to request UTC hourly series. Use `weatherforge.timed_forecast.TimedForecastProvider`
with `TimedLocation` values containing latitude, longitude, and an offset-aware
timestamp. Results include the selected forecast timestamp in UTC. Both results
use Celsius and km/h. City precipitation is in mm and timed forecast rain
probability is a percentage.

`ForecastCache` stores normalized point forecasts on disk by provider and
coordinates. Its result identifies cached and stale data. Callers can request
offline mode to use a stored forecast without making a network request.

## Documentation and verification

- [Architecture](docs/architecture.md) covers package layout and provider contracts.
- [REST API guide](docs/api.md) and [Ethernet IDD](docs/ethernet_idd.md) cover
  HTTP messages, the listener, and port allocation.
- [Component tests](component_test/README.md) shows how to build the wheel from
  source and run the live provider, offline, and socket probes.
- [ORC test migration tracker](docs/orc-test-migration.md) maps original tests to their destinations.

With Doxygen 1.15.0 installed, run `doxygen Doxyfile` from the repository
root. Open `build/doxygen/html/index.html` for the generated guide and Python
reference. A provisioned Forge CI environment can use `forge-ci docs-build`.

## Dependencies

Python 3.11 or later and `requests>=2.32,<3` are required for the current
library. Point, city, and timed forecasts use Requests for Open-Meteo HTTP
calls. The forecast models and interfaces use the Python standard library.
The `dev` and `quality` extras contain development tools.

Install the `radar` extra for Pillow-based tile rendering. HRRR rendering
also requires system GDAL with GRIB support and the commands `gdalinfo`,
`gdal_translate`, and `gdalwarp` on PATH.

From the repository root, install or check the native tools:

```sh
bash scripts/install-system-deps.sh
bash scripts/install-system-deps.sh --check
```

The installer uses `apt-get` for `gdal-bin` on Debian and Ubuntu, with
`sudo` when needed, or `pkg` for `gdal` on Termux. On other Linux
distributions, install GDAL with your system package manager and run
`--check`. The Python wheel keeps GDAL separate from its `radar` extra.

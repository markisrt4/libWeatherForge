# OpenRoadCode weather test migration

The source paths below are relative to OpenRoadCode. The tests and probes in
this repo are based on [OpenRoadCode revision 98109fb](https://github.com/markisrt4/OpenRoadCode/tree/98109fb76f4b63910757a2f2e84dbbb9f3c0f9d4/controllers/weather).
Keep ORC's originals until its weather wiring uses libWeatherForge and the
corresponding library coverage has been verified. Remove duplicate provider
coverage as part of that integration.

## Ported coverage

| ORC source | libWeatherForge destination | ORC integration cleanup |
| --- | --- | --- |
| `controllers/weather/unit_test/test_open_meteo_weather_provider.py` | `tests/test_open_meteo.py` | Remove duplicate provider normalization coverage. |
| `controllers/weather/providers/unit_test/test_nws_weather_alert_provider.py` | `tests/test_nws_weather_alert.py` | Remove duplicate alert parsing and request coverage. Retain ORC alert lifecycle tests. |
| `controllers/weather/unit_test/test_city_weather.py` | `tests/test_city_weather.py` | Remove duplicate provider and aggregation cases. Retain city label and display conversion assertions in ORC. |
| `controllers/weather/unit_test/test_route_weather.py` | `tests/test_timed_forecast.py` | Remove the batch and hourly selection cases after switching providers. Retain route sampling, ETA, dateline, and duration cases in ORC. |
| `controllers/weather/component_test/open_meteo_provider_cli.py` | `component_test/open_meteo_provider_cli.py` | Remove the duplicate live provider probe. |
| `controllers/weather/component_test/city_weather_provider_cli.py` | `component_test/city_weather_provider_cli.py` | Remove the duplicate provider probe. Keep app-specific display coverage in ORC. |
| `controllers/weather/component_test/route_weather_provider_cli.py` | `component_test/timed_forecast_provider_cli.py` | Remove the duplicate live lookup probe. The library probe takes coordinates and a time offset. |
| `controllers/weather/unit_test/test_rainviewer_radar_provider.py` | `tests/test_rainviewer_radar.py` | Remove duplicate frame-discovery coverage. |
| `controllers/weather/component_test/rainviewer_radar_provider_cli.py` | `component_test/rainviewer_radar_provider_cli.py` | Remove the duplicate live metadata probe. |
| `controllers/weather/unit_test/test_hrrr_radar.py` | `tests/test_hrrr_radar.py`, `tests/test_hrrr_tiles.py` | Remove duplicate index, complete-run, decode, coverage, palette, and cache cases. Keep ORC controller and environmental injection cases. |
| `controllers/weather/component_test/hrrr_radar_provider_cli.py` | `component_test/hrrr_radar_provider_cli.py` | Remove the duplicate frame and tile probe after integration. ORC still owns any cached-GPS behavior. |
| `controllers/weather/unit_test/test_hrrr_map_layers.py` | `tests/test_hrrr_map_layers.py` | Remove duplicate field selection, model fallback, and heatmap coloring cases. Keep ORC model overlay controller tests. |
| `controllers/weather/component_test/hrrr_map_layer_cli.py` | `component_test/hrrr_map_layer_cli.py` | Remove the duplicate live provider and rendering probe. Keep ORC HTTP tile integration coverage where applicable. |
| `controllers/weather/unit_test/test_radar_tile_service.py` | `tests/test_rainviewer_tiles.py` | Remove duplicate PNG validation, palette, cache recovery, and failed-fetch retry cases. Keep HTTP handling and frame readiness or retry state in ORC. |
| `controllers/weather/unit_test/test_weather_controller.py` | `tests/test_forecast_cache.py` | Remove duplicate freshness and offline fallback cases after adopting the library cache. Keep app location selection and GPS fallback cases. |

## ORC integration coverage

Keep the GPS provider, weather screen and presenter, city details and overlay,
route overlay, model overlay, radar controller and replay, map command and
renderer, and radar map overlay component tests in ORC. The same applies to
weather composition, offline UI, launchers, messaging, alert lifecycle and
presentation, and UI contract tests. Keep `test_radar_data_status.py` in ORC
for frame health, partial failures, and replay display. Keep an integration
test for migrating any existing ORC weather snapshots if ORC adopts
`ForecastCache`; the library cache stores normalized models in its own format.

## Running the ported checks

With the library installed, run `python -m pytest` for the fixture-based unit
tests. Install the `radar` extra to include the tile tests. Run the live
component probes separately when network access is available. The HRRR
`--output` probe also requires GDAL.

```sh
python component_test/open_meteo_provider_cli.py --latitude 42.33 --longitude -83.05
python component_test/open_meteo_provider_cli.py --latitude 42.33 --longitude -83.05 --cache ./forecast-cache
python component_test/open_meteo_provider_cli.py --latitude 42.33 --longitude -83.05 --cache ./forecast-cache --offline
python component_test/city_weather_provider_cli.py --location 42.33 -83.05
python component_test/timed_forecast_provider_cli.py --location 42.33 -83.05 --hours 2
python component_test/nws_weather_alert_provider_cli.py --latitude 42.33 --longitude -83.05
python component_test/rainviewer_radar_provider_cli.py
python component_test/rainviewer_radar_provider_cli.py --tile 7 34 47 --palette classic --output rainviewer.png
python component_test/hrrr_radar_provider_cli.py --frame 1
python component_test/hrrr_radar_provider_cli.py --frame 1 --output hrrr.png
python component_test/hrrr_map_layer_cli.py --kind wind --location 42.33 -83.05
```

The first cache command populates the cache from Open-Meteo. The offline
command uses that same directory in a separate process. An NWS response with
zero active alerts is a successful probe. The RainViewer tile probe exercises
PNG download, cache validation, and palette conversion with the `radar` extra.

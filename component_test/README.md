# libWeatherForge component tests

Run these probes from the repository root with libWeatherForge installed.
The fixture-based tests under `tests/` cover provider failures, cache
recovery, and HTTP contracts. These probes exercise installed entry points,
a real listening socket, live providers, or system GDAL.

## Terminal dashboard

Build the wheel from the repository root and install it with the extras used
by the dashboard. The build creates the wheel under `dist/`.

```sh
python3 -m venv .venv-probe
. .venv-probe/bin/activate
python -m pip install build
python -m build --wheel
python -m pip install './dist/libweatherforge-0.1.0-py3-none-any.whl[api,moon,radar]'
python -m pip check
python component_test/weatherforge_tui.py
```

The interactive view uses Python's standard-library `curses` module, like
OpenRoadCode's terminal demos. Use **Up/Down** to select a probe, **Enter**
to run it, **A** to run all, and **O** for the offline probes. Press **U** to
toggle metric and US units without rerunning the selected probe. Use
**Page Up/Page Down** to scroll the selected probe's output, **P** to open
its PNG in the system image viewer, and **Q** to quit. On terminals at least
72 columns wide, the probe list is on the left and output is on the right.
The output pane shows the provider and any generated PNG. The footer shows
the location, display units, and selected probe's result. GDAL availability
appears when you select a native rendering probe. Full logs are saved under
`logs/` in the artifact directory.
Use `--plain` for
the numbered menu on terminals without curses.

PNGs, caches, and the API startup log stay under
`build/component-probes/` by default. Use `--output-dir` to select another
directory.

### Termux quality setup

Activate the isolated environment that already has Forge CI installed, then
run `bash scripts/setup-quality-env.sh` from the libWeatherForge root. On
Termux it installs native Ruff and Pillow through `pkg`, then uses Forge CI
to link just Pillow into that environment. The full gate type-checks the
radar modules and needs Pillow even without running live tile probes.
Forge CI still checks the native Ruff version against its pin. Use Linux for
the full gate if Termux's package version differs. GDAL is only needed for
live HRRR rendering.

Probes 7–9 require the system `gdalinfo`, `gdal_translate`, and `gdalwarp`
commands, and `gdalinfo --formats` must list GRIB. Run
`bash scripts/install-system-deps.sh` on Debian, Ubuntu, or Termux, then
`bash scripts/install-system-deps.sh --check` to verify the tools. The wheel's
`radar` extra installs Pillow. RainViewer (probe 6) uses Pillow and saves
`rainviewer.png`.

`--run all` runs the same probes without the menu and returns a nonzero status
on failure. `--run offline` runs the moon and local REST socket probes without
contacting weather providers. The dashboard starts its own temporary loopback
API listener. `--location LATITUDE LONGITUDE` selects a point for the forecast,
alert, and HRRR probes. The RainViewer check uses a fixed tile near Detroit.

**Weather at a glance** combines current conditions, the daily outlook,
active alerts, and lunar illumination for the selected coordinates. It
shares the point forecast cache and marks stale data when used. It reports
each provider's availability separately.

| Area | Probe and expected result |
| --- | --- |
| Current, hourly, and daily forecast | `python component_test/open_meteo_provider_cli.py --latitude 42.33 --longitude -83.05` prints provider attribution and both forecast counts. |
| Persistent forecast cache | Run the point probe with `--cache ./forecast-cache`, then repeat with the same arguments plus `--offline`. The second run reports `Cached: True`. |
| City observations and forecast | `python component_test/city_weather_provider_cli.py --location 42.33 -83.05` prints hourly coverage and a selected value. Recent values are model estimates. |
| Forecast at a coordinate and time | `python component_test/timed_forecast_provider_cli.py --location 42.33 -83.05 --hours 2` prints the requested time and selected forecast hour. |
| NWS alerts | `python component_test/nws_weather_alert_provider_cli.py --latitude 42.33 --longitude -83.05` prints active alerts. A successful empty response is valid. |
| RainViewer metadata and PNG | `python component_test/rainviewer_radar_provider_cli.py --tile 7 34 47 --palette classic` creates a PNG. Omit `--tile` for metadata alone. Tile mode requires the `radar` extra. |
| HRRR reflectivity | `python component_test/hrrr_radar_provider_cli.py --frame 1 --output hrrr.png` prints the model coverage and writes a rendered PNG. Tile mode requires the `radar` extra and GDAL. |
| HRRR temperature and wind | `python component_test/hrrr_map_layer_cli.py --kind wind --location 42.33 -83.05` renders a wind tile. Repeat with `--kind temperature`. Both require the `radar` extra and GDAL. |
| Lunar cycle and position | `python component_test/moon_cycle_cli.py --at 2024-04-08T18:21:00Z --location 42.33 -83.05` reports the phase, next four events, and pointing direction. Requires the `moon` extra and works offline. |
| Lunar track | Add `--track` to the lunar position command to print the next hour of pointing angles every five minutes. Use `--duration-seconds` and `--step-seconds` to change the window. |

## REST over a real socket

Install the `api` and `moon` extras and start the API on the listener listed
in the [Ethernet IDD](../docs/ethernet_idd.md).

```sh
python -m uvicorn weatherforge.api:create_app --factory --host 127.0.0.1 --port 8773
```

From a second terminal, run the offline socket probe.

```sh
python component_test/api_socket_cli.py
```

Expect the OpenAPI route inventory, a fixed lunar calculation, and HTTP 404
for an unregistered frame to pass. For live REST data use the
[API guide](../docs/api.md). For traceability to the original ORC probes, use
the [migration tracker](../docs/orc-test-migration.md).

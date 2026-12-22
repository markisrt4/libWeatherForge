# Architecture proposal

libWeatherForge will be a Python 3.11+ library with an optional REST service.
OpenRoadCode will import the library in-process. Applications that need a
network boundary can install the `api` extra and run the service. Both entry
points use the same provider interfaces, models, and calculations.

## Repository layout

```text
src/weatherforge/
    __init__.py      Public library imports
    models.py        Typed weather data and provider attribution
    *_if.py          Provider interfaces using ABCs and abstract methods
    city.py          City time series and weather summaries
    timed_forecast.py  Hourly forecasts selected by coordinates and time
    alerts.py        Alert models and provider interface
    radar/           Frame discovery, tile handling, and palettes
    moon.py          Offline lunar calculations
    providers/       Open-Meteo, NWS, RainViewer, and HRRR adapters
    api/             Optional HTTP routes and response schemas
tests/               Unit, provider fixture, and HTTP contract tests
docs/                Architecture and integration guides
examples/            Standalone library and HTTP usage
pyproject.toml       Packaging, extras, pytest, Ruff, and mypy configuration
forge-ci.toml        Shared Forge CI policy
```

Use `libweatherforge` as the distribution name and `weatherforge` as the import
name. Follow the sibling repos' setuptools `src` layout and separate `dev` and
`quality` extras. Put HTTP server dependencies in `api` and keep satellite or
device dependencies scoped to the adapters that need them. Document GDAL as a
system dependency for HRRR tile rendering.

Follow ORC's convention of defining each provider contract in a
`*_provider_if.py` module with an `*ProviderIf` abstract base class. Define
operations in terms of immutable domain models. Concrete adapters implement
these interfaces and own transport and resource cleanup. Library callers and
the HTTP layer can accept the interfaces so their behavior can be exercised
with fixtures in place of live providers.

## Weather and OpenRoadCode

The first port uses the point-forecast models, adapter, and normalization
tests from [OpenRoadCode revision 98109fb](https://github.com/markisrt4/OpenRoadCode/tree/98109fb76f4b63910757a2f2e84dbbb9f3c0f9d4/controllers/weather).

- Carry over ORC's Open-Meteo current, hourly, daily, and city forecasts and
  expose hourly lookups for explicit coordinate and time pairs.
  Preserve normalized SI fields in the point models and document the units
  carried by each city and timed forecast field.
- ORC owns route sampling and arrival-time estimates. It passes the resulting
  coordinates and timestamps to the same timed forecast lookup as any caller.
- Bring over NWS active-alert parsing and radar support for RainViewer and HRRR.
  Expose provider identity, data timestamps, and coverage where available.
- Use caller-supplied coordinates and keep ORC's GPS and location fallback wiring
  in its composition layer. Keep provider timeouts and resource ownership
  explicit. Any shared forecast cache must key entries by provider, coordinates,
  and request options, and identify a stale result separately from fresh data.
- Move reusable code with its MIT notices and focused tests. Compare the library
  against ORC fixtures before replacing ORC internals with library calls. Preserve
  ORC's maps, weather screens, GPS behavior, and display-unit conversions.

## REST API

| Method and path | Contract |
| --- | --- |
| `GET /v1/forecast` | Current, hourly, and daily weather for a coordinate pair |
| `POST /v1/city-weather` | Hourly data for a caller-supplied batch of named coordinates |
| `POST /v1/timed-forecasts` | Closest hourly forecasts for a batch of coordinate and timestamp pairs |
| `GET /v1/alerts` | Active NWS alerts for a coordinate pair with coverage status |
| `GET /v1/radar/frames` | Timestamped frames for a supported radar provider |
| `GET /v1/model-layers/{kind}/frame` | The next HRRR temperature or wind frame |
| `GET /v1/tiles/{frame_id}/{z}/{x}/{y}.png` | PNG for a previously discovered frame |
| `GET /v1/moon` | Lunar phase and illumination at an optional timestamp, plus upcoming principal phases |
| `GET /v1/moon/position` | Observer-relative lunar pointing angles and an ENU unit vector |
| `GET /v1/moon/track` | Time-ordered sequence of lunar pointing samples for one observer |

Validate coordinates, timestamps with UTC offsets, and batch sizes before making
provider calls. Use ISO 8601 UTC timestamps for instants and retain forecast
dates as provider-local calendar dates. Use explicit unit suffixes for numeric
fields and `null` for missing measurements. Return `422` for invalid input,
`502` for unusable upstream responses, and `504` for upstream timeouts.
Tile rendering resolves server-issued frame IDs through the configured adapters.
See the [REST API guide](api.md) for request examples and deployment settings.

## Moon cycles

Accept a timezone-aware instant, defaulting to the current UTC time. Calculate
the phase name, waxing or waning state, and illuminated fraction from 0 to 1.
Return the next occurrence of each principal phase in chronological order
(new moon, first quarter, full moon, and last quarter). These are geocentric
calculations and need no coordinates or network calls.

The optional `moon` extra uses Astronomy Engine's bundled pure-Python
calculations. It needs no external ephemeris downloads. The library accepts
input instants from 1900 through 2099 UTC. Current phase names use 45-degree
sectors centered on the conventional phases. Principal event timestamps use
whole seconds and are strictly later than the request time at that precision.

The four April–May 2024 reference events are within one minute of the
published values. The reference table has minute precision.
[U.S. Naval Observatory data](https://aa.usno.navy.mil/api/moon/phases/year?year=2024)

With the `moon` extra installed, the offline component probe accepts an ISO
8601 timestamp with an offset.

```sh
python component_test/moon_cycle_cli.py --at 2024-04-08T18:21:00Z
python component_test/moon_cycle_cli.py --at 2024-04-08T18:21:00Z --location 42.33 -83.05
```

Moon position uses observer-relative equatorial coordinates so the result
includes lunar parallax. The direction points to the Moon's center. The
airless calculation is the default, and standard atmospheric refraction is
optional. Two fixed-date airless positions are checked against PyEphem 4.2.1.
Moon tracks apply the same position model at each UTC sample time and
include both ends of the requested window.

## Forge CI

Use the shared Python `library` profile with schema and policy version 1.
Configure `quality.module_root = "src/weatherforge"`, a 500-line module limit,
and the sibling stage sequence `check`, `types`, `docs`, `size`, `test`,
`build`. Configure strict mypy and enable Markdown link checks. Ensure the
hosted test environment installs the API dependencies so it exercises the
HTTP routes alongside the core library.

The Doxygen docstring check covers every Python module under
`src/weatherforge`, including the optional API and private protocol
declarations. Document checked declarations with `"""! @brief`, every
explicit parameter with `@param` (including `self` and `cls`), and
annotated results with `@return` when they return a value. The repository's
`tests/` and `component_test/` directories sit outside that source root.
Provider interfaces also have a separate contract check for their parameter
and return documentation.

Hosted onboarding requires adding libWeatherForge to the central dispatch
options and the read-only validation jobs' repository checks. The central
type, unit, and build jobs also need a setup path that installs the project's
`dev` and `quality` extras. Add it to the central registry if webhook-triggered
validation is enabled. Start with
a read-only full gate pinned to the pushed commit SHA. Verify the aggregate
`Forge CI / validation` status on an actual PR head before requiring it for
merges. The sibling library jobs test and build on hosted Ubuntu with Python
3.11, 3.12, and 3.13.

The shared policy and hosted rollout are documented in [Forge CI](https://github.com/markisrt4/ForgeMetalWare).

## Delivery order

1. Add the source layout, package metadata, and local Forge CI configuration.
   Register hosted validation in the central repo and verify the first full gate.
2. Extract the weather models and providers in slices, with fixture parity checks.
3. Add the offline moon calculation and wrap the library in the versioned API.
4. Integrate the validated library into ORC and check weather behavior through
   its existing app entry points.

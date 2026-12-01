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
    forecast.py      Point forecasts and forecast caching policy
    city.py          City time series and weather summaries
    route.py         Route sampling and forecasts at estimated arrival times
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

## Weather and OpenRoadCode

The first port uses the point-forecast models, adapter, and normalization
tests from [OpenRoadCode revision 98109fb](https://github.com/markisrt4/OpenRoadCode/tree/98109fb76f4b63910757a2f2e84dbbb9f3c0f9d4/controllers/weather).

- Carry over ORC's Open-Meteo current, hourly, daily, city, and route forecasts.
  Preserve normalized SI fields in the point models and document the units
  carried by each city and route field.
- Define route inputs around geometry, duration, and optional maneuver times.
  ORC can translate its own navigation objects at the integration boundary.
- Bring over NWS active-alert parsing and radar support for RainViewer and HRRR.
  Expose provider identity, data timestamps, and coverage where available.
- Use caller-supplied coordinates and keep ORC's GPS and location fallback wiring
  in its composition layer. Keep provider timeouts and resource ownership
  explicit. Any shared forecast cache must key entries by provider, coordinates,
  and request options, and identify a stale result separately from fresh data.
- Move reusable code with its MIT notices and focused tests. Compare the library
  against ORC fixtures before replacing ORC internals with library calls. Preserve
  ORC's maps, weather screens, GPS behavior, and display-unit conversions.

## Proposed REST API

| Method and path | Contract |
| --- | --- |
| `GET /v1/forecast` | Current, hourly, and daily weather for a coordinate pair |
| `POST /v1/city-weather` | Hourly data for a caller-supplied batch of named coordinates |
| `POST /v1/route-weather` | Forecasts at sampled checkpoints for a route and departure time |
| `GET /v1/alerts` | Active NWS alerts for a coordinate pair with coverage status |
| `GET /v1/radar/frames` | Timestamped frames for a supported radar provider |
| `GET /v1/moon` | Lunar phase and illumination at an optional timestamp, plus upcoming principal phases |

Validate coordinates, timestamps with UTC offsets, and batch sizes before making
provider calls. Use ISO 8601 UTC timestamps for instants and retain forecast
dates as provider-local calendar dates. Use explicit unit suffixes for numeric
fields and `null` for missing measurements. Return `422` for invalid input,
`502` for unusable upstream responses, and `504` for upstream timeouts.
Radar frame discovery can return provider tile templates. A future tile endpoint
would resolve provider frame IDs through the server's configured adapters.

## Moon cycles

Accept a timezone-aware instant, defaulting to the current UTC time. Calculate
the phase name, waxing or waning state, and illuminated fraction from 0 to 1.
Return the next occurrence of each principal phase in chronological order
(new moon, first quarter, full moon, and last quarter). These are geocentric
calculations and need no coordinates or network calls.

Evaluate an offline ephemeris against published phase timestamps before selecting
the implementation. Document its supported date range, accuracy, and any bundled
data in the first release. Test phase boundaries, illumination around new and
full moon, chronological event ordering, and equivalent instants supplied with
different UTC offsets.

## Forge CI

Use the shared Python `library` profile with schema and policy version 1.
Configure `quality.module_root = "src/weatherforge"`, a 500-line module limit,
and the sibling stage sequence `check`, `types`, `docs`, `size`, `test`,
`build`. Configure strict mypy and enable Markdown link checks. Ensure the
hosted test environment installs the API dependencies so it exercises the
HTTP routes alongside the core library.

Hosted onboarding requires adding libWeatherForge to the central dispatch
options and the read-only validation jobs' repository checks. The central
type, unit, and build jobs also need a setup path that installs the project's
`dev` and `quality` extras. Add it to the central registry if webhook-triggered
validation is enabled. Start with
a read-only full gate pinned to the pushed commit SHA. Verify the aggregate
`Forge CI / validation` status on an actual PR head before requiring it for
merges. The sibling library jobs test and build on hosted Ubuntu with Python
3.11, 3.12, and 3.13.

The shared policy and hosted rollout are documented in [Forge CI](https://github.com/markisrt4/forge-ci).

## Delivery order

1. Add the source layout, package metadata, and local Forge CI configuration.
   Register hosted validation in the central repo and verify the first full gate.
2. Extract the weather models and providers in slices, with fixture parity checks.
3. Add the offline moon calculation and wrap the library in the versioned API.
4. Integrate the validated library into ORC and check weather behavior through
   its existing app entry points.

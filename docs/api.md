# REST API

Install the `api` extra for FastAPI and Uvicorn. Add `moon` for lunar
calculations and `radar` for PNG rendering. HRRR rendering also needs
`gdalinfo`, `gdal_translate`, and `gdalwarp` with GRIB support.
Run `bash scripts/install-system-deps.sh` from the repository root to install
those tools on Debian, Ubuntu, or Termux. Use `--check` to verify the tools
without installing packages.

```sh
python -m pip install '.[api,moon,radar]'
python -m uvicorn weatherforge.api:create_app --factory --host 127.0.0.1 --port 8773
```

The service exposes interactive OpenAPI docs at `/docs`. `WEATHERFORGE_CACHE_DIR`
overrides the default cache directory, `~/.cache/weatherforge/api`.
`WEATHERFORGE_NWS_USER_AGENT` overrides the identifying NWS User-Agent.
See the [Ethernet IDD](ethernet_idd.md) for listener ownership and port allocation.

## Forecasts and alerts

- `GET /v1/forecast?latitude=42.33&longitude=-83.05` returns current,
  hourly, and daily data. The default cache freshness window is 600
  seconds. Set `max_age_seconds` from 0 to 86400 or set `offline=true`
  to require a saved forecast. The response includes `fetched_at`,
  `from_cache`, and `stale`.
- `POST /v1/city-weather` accepts an array of up to 12 objects with
  `latitude`, `longitude`, and `name`. Results contain parallel arrays
  for times, temperatures, winds, and precipitation in input order.
- `POST /v1/timed-forecasts` accepts an array of up to 12 objects with
  `latitude`, `longitude`, and `at`. Each result echoes the request and
  includes `status` and `forecast`. A time outside coverage returns
  `"status": "unavailable"` and `"forecast": null` for that item.
- `GET /v1/alerts?latitude=42.33&longitude=-83.05` returns NWS active
  alerts. An empty result has coverage `unknown` because it does not
  establish that NWS covers the location.
- `GET /v1/moon` returns the lunar cycle at the current instant. Supply
  the optional `at` query parameter for a specific instant.
- `GET /v1/moon/position?latitude=42.33&longitude=-83.05` returns the
  topocentric pointing direction and lunar phase. Optional parameters are
  `at` (defaults to now), `altitude_m` (defaults to sea level), and
  `refraction` (defaults to false).
- `GET /v1/moon/track` uses the same coordinates, altitude, and refraction
  options. It accepts an optional offset-aware `start` and returns a
  `samples` array of Moon position objects in chronological order. The
  default window is one hour with a five-minute step. Set
  `duration_seconds` and `step_seconds` to customize the window. Both
  parameters accept 1 through 86,400 seconds, with a maximum of 361
  samples per request. The start and end are always included, so the last
  step can be shorter than requested.

```sh
curl -H 'Content-Type: application/json' \
  --data '[{"latitude":42.33,"longitude":-83.05,"at":"2026-12-02T13:00:00-05:00"}]' \
  http://127.0.0.1:8773/v1/timed-forecasts
```

Send ISO 8601 instants with an explicit offset. Responses emit UTC instants
with a `Z` suffix and keep daily forecast dates in the location's calendar.
Units appear in field names. Point forecast measurements use SI units and
ratios. City and timed forecasts use Celsius and km/h, and timed precipitation
probability is a percentage. Missing measurements are `null`.

For Moon position, `azimuth_deg` increases clockwise from true north in
the range [0, 360). `elevation_deg` is positive above the local horizontal
plane. `direction_enu` is the equivalent unit vector with dimensionless
`east`, `north`, and `up` components. Set `refraction=true` to apply the
standard atmosphere model. The response echoes the setting. Pointing is
relative to true north and the local horizontal plane. Camera orientation,
terrain, and obstructions are handled by the client.

## Radar and model tiles

Use `GET /v1/radar/frames?provider=rainviewer` for observed frames or
`provider=hrrr` for NOAA reflectivity forecasts. Use
`GET /v1/model-layers/temperature/frame` or `/v1/model-layers/wind/frame`
for the next model layer. Each response includes a server-issued frame ID and
a relative XYZ tile URL template.

Fill in the `{z}`, `{x}`, and `{y}` placeholders and GET the URL. The
response is `image/png` with an ETag and a five-minute cache lifetime.
Radar tiles also accept `?palette=classic`. Frame IDs live in a bounded
per-process registry. Use one worker and refresh the frame list after a
restart or a tile 404.

## Errors

Requests with invalid input return 422. Unknown frames and offline cache
misses return 404. Failed upstream requests return 502, and upstream HTTP
timeouts return 504. Lunar or tile endpoints return 503 when their optional
dependencies are missing.

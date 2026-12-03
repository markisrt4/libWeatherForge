# Ethernet Interface Design Description (IDD)

This registry covers libWeatherForge's listening interfaces and follows
[OpenRoadCode's Ethernet IDD](https://github.com/markisrt4/OpenRoadCode/blob/master/docs/ethernet_idd.md).
The Python library can be imported directly without binding a socket. Provider
requests to Open-Meteo, NWS, RainViewer, and NOAA are outbound HTTPS.

## Port registry

| Port | Recommended bind | Owner | Transport | Application protocol | Verification |
| ---: | --- | --- | --- | --- | --- |
| 8773 | `127.0.0.1:8773` | Uvicorn hosting libWeatherForge | TCP | HTTP with JSON and PNG | [Socket probe](../component_test/README.md), [HTTP contract tests](../tests/test_api.py) |

The bind and port are supplied via Uvicorn's `--host` and `--port`. Port 8773 is
the documented launch convention. The app factory itself does not assign a port.
ORC already assigns 8765 to browser position input, so use 8773 when running
both on the same host.

The service has no built-in authentication or TLS configuration. The documented
bind is loopback. Deployments that intentionally expose the service to a LAN
can put an access-controlled HTTPS reverse proxy in front of it. Radar frame
IDs are process-local. Use one worker so discovery and tile requests reach the
same registry.

## HTTP interfaces

| Method and path | Request | Successful response |
| --- | --- | --- |
| `GET /v1/forecast` | Decimal-degree `latitude`, `longitude`; optional `max_age_seconds` and `offline` | Point forecast with current, hourly, daily, and cache status fields |
| `POST /v1/city-weather` | JSON array of 1–12 objects with `latitude`, `longitude`, and `name` | Ordered city series in Celsius, km/h, and mm |
| `POST /v1/timed-forecasts` | JSON array of 1–12 objects with `latitude`, `longitude`, and offset-aware `at` | Ordered results with per-item availability, selected hour, and weather |
| `GET /v1/alerts` | Decimal-degree `latitude` and `longitude` | NWS alerts and coverage status |
| `GET /v1/moon` | Optional offset-aware `at` | Phase, waxing flag, illuminated fraction, and the next four principal events |
| `GET /v1/moon/position` | Decimal-degree `latitude` and `longitude`; optional `at`, `altitude_m`, and `refraction` | True azimuth, elevation, ENU unit vector, phase, and illuminated fraction |
| `GET /v1/moon/track` | Same observer settings as position; optional `start`, `duration_seconds`, and `step_seconds` | Up to 361 chronological position samples with both endpoints included |
| `GET /v1/radar/frames` | Optional `provider` of `rainviewer` or `hrrr` | Radar frame metadata and service-relative XYZ templates |
| `GET /v1/model-layers/{kind}/frame` | `kind` of `temperature` or `wind` | HRRR model frame metadata and XYZ template |
| `GET /v1/tiles/{frame_id}/{z}/{x}/{y}.png` | Discovered frame ID and XYZ indices; optional reflectivity palette | `image/png` with ETag and `Cache-Control: public, max-age=300` |
| `GET /openapi.json`, `GET /docs` | None | OpenAPI schema and interactive documentation |

Coordinates use WGS 84 decimal degrees. Request instants use ISO 8601 with a
UTC offset. Response instants are UTC with a `Z` suffix. Daily forecast dates
are local calendar dates. Missing measurements use JSON `null`. Use the
[API guide](api.md) and the runtime OpenAPI schema for fields and units.

## Error and retry behavior

| Status | Meaning |
| --- | --- |
| 304 | The tile matches the supplied `If-None-Match` value |
| 404 | Unknown frame ID or offline forecast cache miss |
| 422 | Invalid input |
| 502 | Provider or rendering failure |
| 503 | Required optional feature extra is unavailable |
| 504 | Upstream HTTP timeout |

A timed batch can return HTTP 200 with unavailable items. Rediscover a frame
after a tile 404, including after a server restart or registry eviction.

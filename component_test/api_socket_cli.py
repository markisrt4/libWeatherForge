"""Check the WeatherForge API over a real TCP socket without live providers."""

import argparse
import json
from urllib.error import HTTPError
from urllib.request import urlopen

_REQUIRED_PATHS = {
    "/v1/forecast",
    "/v1/city-weather",
    "/v1/timed-forecasts",
    "/v1/alerts",
    "/v1/moon",
    "/v1/moon/position",
    "/v1/moon/track",
    "/v1/radar/frames",
    "/v1/model-layers/{kind}/frame",
    "/v1/tiles/{frame_id}/{z}/{x}/{y}.png",
}


def _get(url: str) -> tuple[int, object]:
    try:
        response = urlopen(url, timeout=5)
    except HTTPError as error:
        with error:
            return error.code, json.load(error)
    with response:
        return response.status, json.load(response)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8773")
    base = parser.parse_args().base_url.rstrip("/")

    status, schema = _get(base + "/openapi.json")
    if (
        status != 200
        or not isinstance(schema, dict)
        or not _REQUIRED_PATHS <= schema["paths"].keys()
    ):
        parser.exit(1, "OpenAPI schema is missing required routes.\n")

    status, cycle = _get(base + "/v1/moon?at=2024-04-08T18%3A21%3A00Z")
    if (
        status != 200
        or not isinstance(cycle, dict)
        or cycle.get("phase") != "new_moon"
        or len(cycle.get("upcoming", [])) != 4
    ):
        parser.exit(1, "Offline moon response did not match the expected contract.\n")

    status, position = _get(
        base + "/v1/moon/position?latitude=42.33&longitude=-83.05&at=2024-04-08T18%3A21%3A00Z"
    )
    if (
        status != 200
        or not isinstance(position, dict)
        or abs(position["azimuth_deg"] - 200.3853) > 0.01
        or set(position["direction_enu"]) != {"east", "north", "up"}
    ):
        parser.exit(1, "Offline moon position did not match the expected contract.\n")

    status, track = _get(
        base + "/v1/moon/track?latitude=42.33&longitude=-83.05&start=2024-04-08T18%3A21%3A00Z"
        "&duration_seconds=600&step_seconds=300"
    )
    if status != 200 or not isinstance(track, dict) or len(track.get("samples", [])) != 3:
        parser.exit(1, "Offline Moon track did not match the expected contract.\n")

    status, _ = _get(base + "/v1/tiles/unregistered-probe-frame/1/0/0.png")
    if status != 404:
        parser.exit(1, "An unregistered frame did not return HTTP 404.\n")
    print("WeatherForge socket probe passed")


if __name__ == "__main__":
    main()

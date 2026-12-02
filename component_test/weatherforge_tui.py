"""Interactive terminal menu for the installed WeatherForge component probes."""

import argparse
import os
import socket
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent


def probe(name: str, *arguments: str) -> bool:
    try:
        return subprocess.run(
            [sys.executable, str(HERE / name), *arguments], timeout=300, check=False
        ).returncode == 0
    except subprocess.TimeoutExpired:
        print("Probe timed out after five minutes.", flush=True)
        return False


def api_probe(output: Path) -> bool:
    log = output / "api-server.log"
    with log.open("wb") as stream, socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        address = f"http://127.0.0.1:{listener.getsockname()[1]}"
        fd = listener.fileno()
        server = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "weatherforge.api:create_app",
             "--factory", "--fd", str(fd)],
            pass_fds=(fd,),
            env={**os.environ, "WEATHERFORGE_CACHE_DIR": str(output / "api-cache")},
            stdout=stream,
            stderr=subprocess.STDOUT,
        )
        listener.close()
        try:
            for _ in range(50):
                if server.poll() is not None:
                    break
                try:
                    with urlopen(address + "/openapi.json", timeout=0.5):
                        pass
                except (URLError, TimeoutError):
                    time.sleep(0.1)
                    continue
                return probe("api_socket_cli.py", "--base-url", address)
            print(f"API listener did not start. See {log}", flush=True)
            return False
        finally:
            if server.poll() is None:
                server.terminate()
                try:
                    server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--location", nargs=2, default=("42.33", "-83.05"),
                        metavar=("LATITUDE", "LONGITUDE"))
    parser.add_argument("--output-dir", type=Path, default=Path("build/component-probes"))
    parser.add_argument("--run", choices=("all", "offline"), help="Run without the menu")
    args = parser.parse_args()

    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=True)
    lat, lon = args.location
    point = ("--latitude", lat, "--longitude", lon)
    location = ("--location", lat, lon)
    cache = ("--cache", str(output / "forecast-cache"))
    ready = False

    def point_forecast() -> bool:
        nonlocal ready
        ready = probe("open_meteo_provider_cli.py", *point, *cache)
        return ready

    def offline_cache() -> bool:
        return probe("open_meteo_provider_cli.py", *point, *cache, "--offline")

    checks: list[tuple[str, Callable[[], bool]]] = [
        ("Open-Meteo point forecast and cache", point_forecast),
        ("Cached point forecast offline", offline_cache),
        ("Open-Meteo city forecast", lambda: probe("city_weather_provider_cli.py", *location)),
        ("Open-Meteo timed forecast", lambda: probe("timed_forecast_provider_cli.py", *location)),
        ("NWS alerts", lambda: probe("nws_weather_alert_provider_cli.py", *point)),
        ("RainViewer PNG and Classic palette", lambda: probe(
            "rainviewer_radar_provider_cli.py", "--tile", "7", "34", "47", "--palette", "classic",
            "--cache", str(output / "rainviewer-cache"), "--output", str(output / "rainviewer.png"),
            "--verify-cache",
        )),
        ("HRRR reflectivity", lambda: probe(
            "hrrr_radar_provider_cli.py", *location, "--cache", str(output / "hrrr-cache"),
            "--output", str(output / "hrrr.png"), "--verify-cache",
        )),
        ("HRRR temperature", lambda: probe(
            "hrrr_map_layer_cli.py", "--kind", "temperature", *location,
            "--cache", str(output / "hrrr-cache"), "--output", str(output / "temperature.png"),
        )),
        ("HRRR wind", lambda: probe(
            "hrrr_map_layer_cli.py", "--kind", "wind", *location,
            "--cache", str(output / "hrrr-cache"), "--output", str(output / "wind.png"),
        )),
        ("Moon phases offline", lambda: probe("moon_cycle_cli.py", "--at", "2024-04-08T18:21:00Z")),
        ("REST API over loopback", lambda: api_probe(output)),
    ]
    status: dict[int, str] = {}

    def run(indices: range | tuple[int, ...], *, batch: bool = False) -> int:
        for index in indices:
            label, execute = checks[index]
            print(f"\n{label}", flush=True)
            if batch and index == 1 and not ready:
                status[index] = "SKIP (point forecast failed)"
            else:
                status[index] = "PASS" if execute() else "FAIL"
            print(status[index], flush=True)
        print("\nResults", flush=True)
        for index in indices:
            print(f"  {status[index]:28} {checks[index][0]}", flush=True)
        print(f"\nArtifacts and caches: {output}", flush=True)
        return int(any(status[index] == "FAIL" for index in indices))

    if args.run == "offline":
        return run((9, 10))
    if args.run == "all":
        return run(range(len(checks)), batch=True)

    while True:
        print("\nWeatherForge component tests")
        for index, (label, _) in enumerate(checks, start=1):
            print(f" {index:2}  {label:36} {status.get(index - 1, '')}")
        try:
            selection = input("\nSelect a probe, A for all, or Q to quit: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            return 0
        if selection == "q":
            return 0
        if selection == "a":
            run(range(len(checks)), batch=True)
        elif selection.isdecimal() and 1 <= int(selection) <= len(checks):
            run((int(selection) - 1,))
        else:
            print("Enter a listed number, A, or Q.")


if __name__ == "__main__":
    raise SystemExit(main())

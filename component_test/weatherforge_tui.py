"""Interactive terminal menu for the installed WeatherForge component probes."""

import argparse
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
from collections import deque
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
OFFLINE_PROBES = (9, 10)
GDAL_PROBES = {6, 7, 8}
PNG_ARTIFACTS = {5: "rainviewer.png", 6: "hrrr.png", 7: "temperature.png", 8: "wind.png"}


@lru_cache(maxsize=1)
def gdal_problem() -> str | None:
    missing = [tool for tool in ("gdalinfo", "gdal_translate", "gdalwarp") if not shutil.which(tool)]
    if missing:
        return "Missing GDAL commands: " + ", ".join(missing)
    try:
        formats = subprocess.run(
            ["gdalinfo", "--formats"], capture_output=True, text=True, timeout=5, check=True
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return "Could not check GDAL's formats"
    if not any(line.lstrip().startswith("GRIB ") for line in formats.splitlines()):
        return "Installed GDAL has no GRIB support"
    return None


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


def _curses_dashboard(
    labels: list[str], output: Path, latitude: str, longitude: str
) -> None:
    import curses

    logs = output / "logs"
    logs.mkdir(exist_ok=True)

    def dashboard(screen: curses.window) -> None:
        screen.keypad(True)
        screen.timeout(100)
        if curses.has_colors():
            curses.start_color()
            curses.init_pair(1, curses.COLOR_GREEN, curses.COLOR_BLACK)
            curses.init_pair(2, curses.COLOR_RED, curses.COLOR_BLACK)
            curses.init_pair(3, curses.COLOR_YELLOW, curses.COLOR_BLACK)
        colors = {
            "PASS": curses.color_pair(1),
            "FAIL": curses.color_pair(2),
            "RUNNING": curses.color_pair(3),
        } if curses.has_colors() else {}
        status = ["READY"] * len(labels)
        selected = 0
        scroll = 0
        pending: deque[int] = deque()
        active: tuple[int, subprocess.Popen[bytes]] | None = None
        viewer: subprocess.Popen[bytes] | None = None
        notice = ""

        def draw(
            row: int, column: int, text: str, attributes: int = 0, limit: int | None = None
        ) -> None:
            height, width = screen.getmaxyx()
            if 0 <= row < height and 0 <= column < width - 1:
                try:
                    available = width - column - 1
                    screen.addnstr(
                        row, column, text,
                        available if limit is None else min(available, limit), attributes,
                    )
                except curses.error:
                    pass

        def log_path(index: int) -> Path:
            return logs / f"probe-{index + 1:02}.log"

        def start(index: int) -> subprocess.Popen[bytes]:
            with log_path(index).open("wb") as stream:
                return subprocess.Popen(
                    [
                        sys.executable, "-u", str(Path(__file__).resolve()),
                        "--probe", str(index + 1), "--location", latitude, longitude,
                        "--output-dir", str(output),
                    ],
                    stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT,
                    start_new_session=True,
                )

        def show_output(top: int, column: int, height: int) -> None:
            try:
                with log_path(selected).open("rb") as stream:
                    stream.seek(max(0, stream.seek(0, os.SEEK_END) - 64 * 1024))
                    lines = stream.read().decode(errors="replace").splitlines()
            except FileNotFoundError:
                lines = ["Run this probe to view its output."]
            start_line = max(0, len(lines) - height - scroll)
            for row, line in enumerate(lines[start_line:start_line + height], top):
                draw(row, column, "".join(char if char.isprintable() else " " for char in line))

        try:
            while True:
                completed = None
                if viewer is not None and viewer.poll() is not None:
                    if viewer.returncode:
                        notice = "Image viewer could not open the PNG. Use the displayed path."
                    viewer = None
                if active is not None:
                    index, process = active
                    if process.poll() is not None:
                        status[index] = "PASS" if process.returncode == 0 else "FAIL"
                        completed = index
                        active = None
                if active is None and pending:
                    next_index = pending.popleft()
                    if completed == selected:
                        selected = next_index
                        scroll = 0
                    index = next_index
                    if index == 1 and status[0] == "FAIL":
                        status[index] = "SKIP"
                        log_path(index).write_text("Point forecast failed.\n", encoding="utf-8")
                    else:
                        status[index] = "RUNNING"
                        active = index, start(index)

                screen.erase()
                height, width = screen.getmaxyx()
                draw(0, 1, "WeatherForge component tests", curses.A_BOLD)
                split = width >= 72
                sidebar = min(45, width // 2) if split else width - 1
                footer = max(4, height - 6)
                visible = min(len(labels), max(1, footer - 3 if split else (footer - 4) // 2))
                first = min(max(0, selected - visible + 1), len(labels) - visible)
                draw(2, 1, "Probes", curses.A_BOLD)
                for row, index in enumerate(range(first, first + visible), 3):
                    highlight = curses.A_REVERSE if selected == index else 0
                    state_column = max(14, sidebar - 8)
                    draw(row, 1, f"{index + 1:2}  {labels[index]}", highlight, state_column - 2)
                    draw(row, state_column, status[index], highlight | colors.get(status[index], 0))
                top, column = (2, sidebar + 2) if split else (visible + 3, 1)
                if split:
                    for row in range(2, footer):
                        draw(row, sidebar, "|", curses.A_DIM)
                draw(top, column, f"Output  {labels[selected]}", curses.A_BOLD)
                output_height = max(0, footer - top - 1)
                show_output(top + 1, column, output_height)
                draw(footer, 1, "-" * max(0, width - 2), curses.A_DIM)
                requirement = gdal_problem() or "GDAL with GRIB available"
                draw(footer + 1, 1, f"Location {latitude}, {longitude} | {requirement}")
                artifact = output / PNG_ARTIFACTS[selected] if selected in PNG_ARTIFACTS else None
                if artifact is not None:
                    draw(footer + 2, 1, f"PNG  {artifact}" + (
                        "" if artifact.is_file() else " (not generated yet)"
                    ))
                else:
                    draw(footer + 2, 1, f"Log  {log_path(selected)}")
                draw(footer + 3, 1, notice or "Probes 7–9 require system GDAL with GRIB support.")
                draw(height - 2, 1, "Up/Down Select | Enter Run | A All | O Offline", curses.A_BOLD)
                draw(height - 1, 1, "PgUp/PgDn Scroll output | P Open PNG | Q Quit")
                screen.refresh()

                key = screen.getch()
                if key in (ord("q"), ord("Q"), 27):
                    return
                if key in (curses.KEY_UP, curses.KEY_DOWN):
                    selected = (selected + (-1 if key == curses.KEY_UP else 1)) % len(labels)
                    scroll = 0
                    notice = ""
                elif key in (curses.KEY_PPAGE, curses.KEY_NPAGE):
                    delta = max(1, output_height)
                    scroll = max(0, scroll + (delta if key == curses.KEY_PPAGE else -delta))
                elif key in (ord("p"), ord("P")):
                    opener = shutil.which("termux-open") or shutil.which("xdg-open")
                    if artifact is None or not artifact.is_file():
                        notice = "No PNG is available for the selected probe."
                    elif not opener:
                        notice = "No image opener found. Open the PNG path shown below."
                    elif viewer is None:
                        try:
                            viewer = subprocess.Popen(
                                [opener, str(artifact)], stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            )
                            notice = "Opening the PNG in your system viewer."
                        except OSError as error:
                            notice = f"Could not start image viewer: {error}"
                elif active is None and not pending:
                    if key in (10, 13, curses.KEY_ENTER):
                        status[selected] = "RUNNING"
                        active = selected, start(selected)
                        scroll = 0
                    elif key in (ord("a"), ord("A"), ord("o"), ord("O")):
                        pending.extend(OFFLINE_PROBES if chr(key).lower() == "o" else range(len(labels)))
                        for index in pending:
                            status[index] = "QUEUED"
                        selected = pending[0]
                        scroll = 0
        finally:
            if active is not None:
                _, process = active
                try:
                    os.killpg(process.pid, signal.SIGTERM)
                    process.wait(timeout=5)
                except ProcessLookupError:
                    process.wait()
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait()

    try:
        curses.wrapper(dashboard)
    except curses.error as error:
        raise RuntimeError("Unable to initialize the curses dashboard") from error


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--location", nargs=2, default=("42.33", "-83.05"),
                        metavar=("LATITUDE", "LONGITUDE"))
    parser.add_argument("--output-dir", type=Path, default=Path("build/component-probes"))
    parser.add_argument("--run", choices=("all", "offline"), help="Run without the menu")
    parser.add_argument("--plain", action="store_true", help="Use the line-based menu")
    parser.add_argument("--probe", type=int, help=argparse.SUPPRESS)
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
                problem = gdal_problem() if index in GDAL_PROBES else None
                if problem:
                    print(problem, flush=True)
                    status[index] = "FAIL"
                else:
                    status[index] = "PASS" if execute() else "FAIL"
            print(status[index], flush=True)
        print("\nResults", flush=True)
        for index in indices:
            print(f"  {status[index]:28} {checks[index][0]}", flush=True)
        print(f"\nArtifacts and caches: {output}", flush=True)
        return int(any(status[index] == "FAIL" for index in indices))

    if args.probe is not None:
        if not 1 <= args.probe <= len(checks):
            parser.error("Probe number is out of range")
        return run((args.probe - 1,))
    if args.run == "offline":
        return run(OFFLINE_PROBES)
    if args.run == "all":
        return run(range(len(checks)), batch=True)

    if (
        not args.plain
        and sys.stdin.isatty()
        and sys.stdout.isatty()
        and os.environ.get("TERM") not in (None, "", "dumb")
    ):
        try:
            _curses_dashboard([label for label, _ in checks], output, lat, lon)
            return 0
        except (ImportError, RuntimeError) as error:
            print(f"Curses unavailable ({error}). Using the plain menu.")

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

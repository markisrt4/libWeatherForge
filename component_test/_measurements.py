"""Share measurements between command-line probes and the terminal display."""

import json
import os

_RECORD = "@weatherforge:measurement "


def _format(label: str, value: float | None, unit: str, system: str) -> str:
    if value is None:
        return f"{label}: unavailable"
    if system != "native":
        if unit == "K":
            value, unit = value - 273.15, "°C"
        if unit == "m/s":
            value, unit = value * 3.6, "km/h"
        if system == "us":
            if unit == "°C":
                value, unit = value * 1.8 + 32, "°F"
            elif unit == "km/h":
                value, unit = value / 1.609344, "mph"
            elif unit == "mm":
                value, unit = value / 25.4, "in"
    digits = 2 if unit == "in" else 1
    return f"{label}: {value:.{digits}f} {unit}"


def measurement(label: str, value: float | None, unit: str) -> None:
    """Write a measurement with enough information to change display units later."""
    if os.environ.get("WEATHERFORGE_TUI") == "1":
        print(_RECORD + json.dumps((label, value, unit), ensure_ascii=False), flush=True)
    else:
        print(_format(label, value, unit, "native"), flush=True)


def render_line(line: str, system: str) -> str:
    """Render a recorded measurement or pass through ordinary probe output."""
    if not line.startswith(_RECORD):
        return line
    try:
        label, value, unit = json.loads(line.removeprefix(_RECORD))
        return _format(label, value, unit, system)
    except (ValueError, TypeError):
        # A subprocess may be in the middle of writing the final record.
        return ""

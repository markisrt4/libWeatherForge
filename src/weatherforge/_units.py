# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Pure conversion functions for OpenRoadCode's SI-normalized values."""


def celsius_to_kelvin(value: float | None) -> float | None:
    """Convert degrees Celsius to absolute temperature in kelvin."""
    return None if value is None else value + 273.15


def kilometers_per_hour_to_meters_per_second(value: float | None) -> float | None:
    """Convert kilometers per hour to meters per second."""
    return None if value is None else value / 3.6


def centimeters_to_meters(value: float | None) -> float | None:
    """Convert centimeters to meters."""
    return None if value is None else value * 0.01


def millimeters_to_meters(value: float | None) -> float | None:
    """Convert millimeters to meters."""
    return None if value is None else value * 0.001


def hectopascals_to_pascals(value: float | None) -> float | None:
    """Convert hectopascals to pascals."""
    return None if value is None else value * 100.0


def percent_to_ratio(value: float | None) -> float | None:
    """Convert a percentage to a unitless ratio."""
    return None if value is None else value * 0.01

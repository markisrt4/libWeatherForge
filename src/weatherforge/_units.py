# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Pure conversion functions for OpenRoadCode's SI-normalized values."""


def celsius_to_kelvin(value: float | None) -> float | None:
    """! @brief Convert degrees Celsius to absolute temperature in kelvin.

    @param value Temperature in degrees Celsius, or None for missing data.
    @return Absolute temperature in kelvin, or None when the input is missing.
    """
    return None if value is None else value + 273.15


def kilometers_per_hour_to_meters_per_second(value: float | None) -> float | None:
    """! @brief Convert kilometers per hour to meters per second.

    @param value Speed in kilometers per hour, or None for missing data.
    @return Speed in meters per second, or None when the input is missing.
    """
    return None if value is None else value / 3.6


def centimeters_to_meters(value: float | None) -> float | None:
    """! @brief Convert centimeters to meters.

    @param value Depth in centimeters, or None for missing data.
    @return Depth in meters, or None when the input is missing.
    """
    return None if value is None else value * 0.01


def millimeters_to_meters(value: float | None) -> float | None:
    """! @brief Convert millimeters to meters.

    @param value Depth in millimeters, or None for missing data.
    @return Depth in meters, or None when the input is missing.
    """
    return None if value is None else value * 0.001


def hectopascals_to_pascals(value: float | None) -> float | None:
    """! @brief Convert hectopascals to pascals.

    @param value Pressure in hectopascals, or None for missing data.
    @return Pressure in pascals, or None when the input is missing.
    """
    return None if value is None else value * 100.0


def percent_to_ratio(value: float | None) -> float | None:
    """! @brief Convert a percentage to a unitless ratio.

    @param value Percentage on the 0-to-100 scale, or None for missing data.
    @return The percentage divided by 100, or None when the input is missing.
    """
    return None if value is None else value * 0.01

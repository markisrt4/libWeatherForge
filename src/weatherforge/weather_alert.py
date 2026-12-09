# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Provider-neutral weather alert domain model."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class WeatherAlertSeverity(StrEnum):
    """! @brief Represent reported weather impact, with an unknown category for unmapped values."""

    EXTREME = "extreme"
    SEVERE = "severe"
    MODERATE = "moderate"
    MINOR = "minor"
    UNKNOWN = "unknown"


class WeatherAlertUrgency(StrEnum):
    """! @brief Represent the reported timing of an alert's need for action or attention."""

    IMMEDIATE = "immediate"
    EXPECTED = "expected"
    FUTURE = "future"
    PAST = "past"
    UNKNOWN = "unknown"


class WeatherAlertCertainty(StrEnum):
    """! @brief Represent whether the issuing provider observed or expects the event."""

    OBSERVED = "observed"
    LIKELY = "likely"
    POSSIBLE = "possible"
    UNLIKELY = "unlikely"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class WeatherAlert:
    """! @brief Normalized provider alert with opaque provider identity.

    Effective time is required. Onset and expiration are optional. Suppliers may
    retain the original UTC offsets in their event times.
    """

    identifier: str
    event: str
    headline: str
    description: str
    instruction: str | None
    severity: WeatherAlertSeverity
    urgency: WeatherAlertUrgency
    certainty: WeatherAlertCertainty
    effective_at: datetime
    onset_at: datetime | None
    expires_at: datetime | None
    sender: str
    source: str

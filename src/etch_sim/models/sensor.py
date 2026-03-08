"""Sensor configuration and reading data models."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SensorConfig:
    """Defines a single sensor's characteristics."""

    name: str
    unit: str
    min_value: float
    max_value: float
    precision: float
    noise_std_fraction: float
    noise_std_absolute: float
    response_time_s: float
    drift_rate: float = 0.0
    group: str = "general"


@dataclass
class SensorReading:
    """A single sensor measurement at a point in time."""

    sensor_name: str
    timestamp_s: float
    value: float
    setpoint: float
    unit: str

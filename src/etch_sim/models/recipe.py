"""Recipe and process phase data models."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class ProcessPhase(Enum):
    """The seven phases of a plasma etch process, in order."""

    PUMP_DOWN = "pump_down"
    GAS_STABILIZATION = "gas_stabilization"
    PLASMA_IGNITION = "plasma_ignition"
    MAIN_ETCH = "main_etch"
    OVER_ETCH = "over_etch"
    PUMP_PURGE = "pump_purge"
    VENT = "vent"


@dataclass(frozen=True)
class GasFlows:
    """Target gas flow setpoints in sccm."""

    cf4: float = 0.0
    o2: float = 0.0
    chf3: float = 0.0
    ar: float = 0.0
    sf6: float = 0.0
    he_backside: float = 0.0


@dataclass(frozen=True)
class RFSettings:
    """RF power configuration for a recipe step."""

    source_power_w: float = 0.0
    bias_power_w: float = 0.0
    frequency_mhz: float = 13.56


@dataclass(frozen=True)
class RecipeStep:
    """One step within a recipe, corresponding to a ProcessPhase."""

    phase: ProcessPhase
    duration_s: float
    duration_tolerance_s: float = 0.0
    pressure_setpoint_mtorr: float = 0.0
    gas_flows: GasFlows = field(default_factory=GasFlows)
    rf_settings: RFSettings = field(default_factory=RFSettings)
    esc_voltage_v: float = 0.0
    he_backside_pressure_torr: float = 0.0
    chuck_temp_c: float = 20.0
    endpoint_detection: bool = False


@dataclass
class Recipe:
    """Complete etch recipe: an ordered sequence of RecipeSteps."""

    name: str
    description: str
    steps: list[RecipeStep]
    wafer_type: str = "silicon"
    target_etch_depth_nm: float = 0.0

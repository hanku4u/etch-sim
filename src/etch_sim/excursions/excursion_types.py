"""Correlated multi-sensor excursion pattern definitions."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

import numpy as np

from ..models.process_state import ProcessState
from ..models.recipe import ProcessPhase


class ExcursionType(Enum):
    """Types of process excursions."""

    GAS_DELIVERY_DRIFT = "gas_delivery_drift"
    RF_MATCH_INSTABILITY = "rf_match_instability"
    TEMPERATURE_EXCURSION = "temperature_excursion"
    PRESSURE_SPIKE = "pressure_spike"
    ENDPOINT_MISS = "endpoint_miss"
    PARTIAL_PLASMA_EXTINCTION = "partial_plasma_extinction"


@dataclass
class ExcursionDefinition:
    """Defines an excursion pattern to apply to a wafer."""

    excursion_type: ExcursionType
    severity: float  # 0.0 to 1.0
    rng_seed: int

    def applies_to_phase(self, phase: ProcessPhase) -> bool:
        """Check if this excursion is active during a given phase."""
        active_phases = _EXCURSION_PHASES[self.excursion_type]
        return phase in active_phases

    def apply(self, state: ProcessState) -> None:
        """Modify process state to reflect the excursion."""
        rng = np.random.default_rng(
            self.rng_seed + int(state.timestamp_s * 100)
        )
        _EXCURSION_APPLIERS[self.excursion_type](state, self.severity, rng)


def _apply_gas_delivery_drift(
    state: ProcessState, severity: float, rng: np.random.Generator
) -> None:
    """One or more MFCs drift 5-15% from setpoint."""
    drift_pct = 0.05 + 0.10 * severity
    gas_sensors = ["cf4_flow", "chf3_flow", "o2_flow", "sf6_flow", "ar_flow"]
    # Drift 1-3 gas channels
    num_affected = max(1, int(severity * 3))
    affected = rng.choice(gas_sensors, size=min(num_affected, len(gas_sensors)), replace=False)
    for gas in affected:
        current = state.readings.get(gas, 0.0)
        if current > 0:
            direction = rng.choice([-1, 1])
            state.readings[gas] = current * (1.0 + direction * drift_pct)

    # Cascading: pressure shifts slightly
    pressure = state.readings.get("chamber_pressure", 50.0)
    state.readings["chamber_pressure"] = pressure * (1.0 + 0.03 * severity * rng.choice([-1, 1]))


def _apply_rf_match_instability(
    state: ProcessState, severity: float, rng: np.random.Generator
) -> None:
    """Reflected power oscillates, matching network caps hunt."""
    forward = state.readings.get("rf_forward_power", 0.0)
    if forward <= 0:
        return
    # Reflected power spikes to 10-30% of forward
    reflected_fraction = 0.10 + 0.20 * severity
    oscillation = np.sin(state.timestamp_s * 2 * np.pi * 0.5) * 0.5 + 0.5
    state.readings["rf_reflected_power"] = forward * reflected_fraction * (0.5 + oscillation * 0.5)

    # Forward power drops slightly due to matching issue
    state.readings["rf_forward_power"] = forward * (1.0 - 0.05 * severity)

    # Matching network caps oscillate
    state.readings["match_load_cap"] += 15.0 * severity * np.sin(state.timestamp_s * 3)
    state.readings["match_tune_cap"] += 10.0 * severity * np.cos(state.timestamp_s * 2.5)

    # DC bias becomes unstable
    dc_bias = state.readings.get("dc_bias_voltage", 0.0)
    state.readings["dc_bias_voltage"] = dc_bias * (1.0 + 0.15 * severity * rng.normal())


def _apply_temperature_excursion(
    state: ProcessState, severity: float, rng: np.random.Generator
) -> None:
    """He backside leak causes wafer temp rise."""
    # He backside pressure drops
    he_pressure = state.readings.get("he_backside_pressure", 8.0)
    state.readings["he_backside_pressure"] = he_pressure * (1.0 - 0.6 * severity)

    # Wafer temperature rises 10-30 degC
    wafer_temp = state.readings.get("wafer_temperature", 25.0)
    temp_rise = 10.0 + 20.0 * severity
    state.readings["wafer_temperature"] = wafer_temp + temp_rise

    # Etch rate shifts due to temperature dependence
    etch_rate = state.readings.get("etch_rate", 0.0)
    if etch_rate > 0:
        state.readings["etch_rate"] = etch_rate * (1.0 + 0.15 * severity)


def _apply_pressure_spike(
    state: ProcessState, severity: float, rng: np.random.Generator
) -> None:
    """Chamber pressure spikes then recovers."""
    pressure = state.readings.get("chamber_pressure", 50.0)
    spike_magnitude = pressure * (0.20 + 0.30 * severity)
    # Spike with exponential decay over ~10s
    t_mod = state.timestamp_s % 20.0  # Periodic spikes
    if t_mod < 10.0:
        spike = spike_magnitude * np.exp(-t_mod / 3.0)
        state.readings["chamber_pressure"] = pressure + spike

    # Throttle valve reacts
    tv = state.readings.get("throttle_valve_position", 50.0)
    state.readings["throttle_valve_position"] = min(100.0, tv + 10.0 * severity)

    # Turbo pump speed increases under load
    turbo = state.readings.get("turbo_pump_speed", 55000.0)
    state.readings["turbo_pump_speed"] = turbo * (1.0 + 0.02 * severity)


def _apply_endpoint_miss(
    state: ProcessState, severity: float, rng: np.random.Generator
) -> None:
    """OES endpoint signal doesn't drop cleanly."""
    if state.phase == ProcessPhase.OVER_ETCH:
        # SiF4 signal remains elevated instead of dropping
        sif4 = state.readings.get("oes_sif4_440nm", 0.0)
        state.readings["oes_sif4_440nm"] = sif4 * (1.0 + 1.5 * severity)

        # Other OES signals shift
        for key in ["oes_f_703nm", "oes_cf2_252nm"]:
            val = state.readings.get(key, 0.0)
            state.readings[key] = val * (1.0 + 0.2 * severity)

        # Etch rate higher than expected (over-etching)
        etch_rate = state.readings.get("etch_rate", 0.0)
        if etch_rate > 0:
            state.readings["etch_rate"] = etch_rate * (1.0 + 0.3 * severity)


def _apply_partial_plasma_extinction(
    state: ProcessState, severity: float, rng: np.random.Generator
) -> None:
    """Momentary plasma instability: power and OES collapse briefly."""
    # Create intermittent instability
    t_mod = state.timestamp_s % 15.0
    if t_mod < 3.0 * severity:
        drop_factor = 1.0 - 0.7 * severity * np.exp(-t_mod / (severity + 0.1))

        # RF power drops
        for key in ["rf_forward_power", "rf_bias_power"]:
            val = state.readings.get(key, 0.0)
            state.readings[key] = val * drop_factor

        # All OES signals collapse
        for key in ["oes_f_703nm", "oes_o_777nm", "oes_cf2_252nm", "oes_sif4_440nm"]:
            val = state.readings.get(key, 0.0)
            state.readings[key] = val * drop_factor

        # Reflected power spikes
        forward = state.readings.get("rf_forward_power", 0.0)
        state.readings["rf_reflected_power"] = forward * 0.4 * severity

        # Etch rate drops
        etch_rate = state.readings.get("etch_rate", 0.0)
        state.readings["etch_rate"] = etch_rate * drop_factor


# Mapping of excursion type to which phases they are active in
_EXCURSION_PHASES: dict[ExcursionType, set[ProcessPhase]] = {
    ExcursionType.GAS_DELIVERY_DRIFT: {
        ProcessPhase.MAIN_ETCH,
        ProcessPhase.OVER_ETCH,
    },
    ExcursionType.RF_MATCH_INSTABILITY: {
        ProcessPhase.MAIN_ETCH,
        ProcessPhase.OVER_ETCH,
    },
    ExcursionType.TEMPERATURE_EXCURSION: {
        ProcessPhase.MAIN_ETCH,
    },
    ExcursionType.PRESSURE_SPIKE: {
        ProcessPhase.GAS_STABILIZATION,
        ProcessPhase.MAIN_ETCH,
        ProcessPhase.OVER_ETCH,
    },
    ExcursionType.ENDPOINT_MISS: {
        ProcessPhase.OVER_ETCH,
    },
    ExcursionType.PARTIAL_PLASMA_EXTINCTION: {
        ProcessPhase.MAIN_ETCH,
    },
}

# Mapping of excursion type to apply function
_EXCURSION_APPLIERS = {
    ExcursionType.GAS_DELIVERY_DRIFT: _apply_gas_delivery_drift,
    ExcursionType.RF_MATCH_INSTABILITY: _apply_rf_match_instability,
    ExcursionType.TEMPERATURE_EXCURSION: _apply_temperature_excursion,
    ExcursionType.PRESSURE_SPIKE: _apply_pressure_spike,
    ExcursionType.ENDPOINT_MISS: _apply_endpoint_miss,
    ExcursionType.PARTIAL_PLASMA_EXTINCTION: _apply_partial_plasma_extinction,
}

"""Inter-sensor correlation engine enforcing physical relationships."""

from __future__ import annotations

import numpy as np

from ..models.process_state import ProcessState
from ..models.recipe import ProcessPhase


class CorrelationEngine:
    """Enforces physical relationships between sensor readings.

    Called after all individual sensor models have updated,
    this module adjusts values to maintain physical consistency.
    """

    def __init__(self, rng_seed: int = 42) -> None:
        self._rng = np.random.default_rng(rng_seed)

    def apply(self, state: ProcessState) -> None:
        """Modify state.readings in-place to enforce correlations."""
        self._pressure_throttle_correlation(state)
        self._rf_reflected_from_forward(state)
        self._dc_bias_from_rf(state)
        self._oes_from_plasma(state)
        self._etch_rate_from_conditions(state)
        self._turbo_speed_from_pressure(state)
        self._wafer_temp_from_chuck_and_plasma(state)
        self._matching_network_from_conditions(state)

    def _pressure_throttle_correlation(self, state: ProcessState) -> None:
        """Throttle valve position tracks pressure control."""
        pressure = state.readings.get("chamber_pressure", 0.0)
        setpoint = state.setpoints.get("chamber_pressure", 0.0)

        if state.phase == ProcessPhase.PUMP_DOWN:
            state.readings["throttle_valve_position"] = 100.0
        elif state.phase == ProcessPhase.VENT:
            state.readings["throttle_valve_position"] = 0.0
        elif setpoint > 0:
            base_position = max(5.0, min(95.0, 100.0 - (setpoint / 10.0)))
            error = pressure - setpoint
            adjustment = error * 0.5
            state.readings["throttle_valve_position"] = max(
                0.0, min(100.0, base_position + adjustment)
            )
        else:
            state.readings["throttle_valve_position"] = 100.0

    def _rf_reflected_from_forward(self, state: ProcessState) -> None:
        """Reflected power: <5% of forward when matched, spikes at ignition."""
        forward = state.readings.get("rf_forward_power", 0.0)
        if forward <= 0:
            state.readings["rf_reflected_power"] = 0.0
            return

        if state.phase == ProcessPhase.PLASMA_IGNITION:
            # Higher reflected during ignition transient
            fraction = 0.05 + 0.30 * max(0.0, 1.0 - state.phase_progress * 3)
        else:
            fraction = 0.02 + 0.01 * self._rng.random()

        noise = self._rng.normal(0, forward * 0.003)
        state.readings["rf_reflected_power"] = max(0.0, forward * fraction + noise)

    def _dc_bias_from_rf(self, state: ProcessState) -> None:
        """DC bias voltage: V_dc ~ -k * sqrt(P_bias)."""
        bias_power = state.readings.get("rf_bias_power", 0.0)
        if bias_power <= 0:
            state.readings["dc_bias_voltage"] = 0.0
            return

        pressure = state.readings.get("chamber_pressure", 50.0)
        k = 15.0 * (50.0 / max(pressure, 1.0)) ** 0.3
        noise = self._rng.normal(0, 0.5)
        state.readings["dc_bias_voltage"] = -k * np.sqrt(bias_power) + noise

    def _oes_from_plasma(self, state: ProcessState) -> None:
        """OES intensities from RF power, gas flows, and etch progress."""
        rf_power = state.readings.get("rf_forward_power", 0.0)
        if rf_power <= 0:
            for key in [
                "oes_f_703nm",
                "oes_o_777nm",
                "oes_cf2_252nm",
                "oes_sif4_440nm",
            ]:
                state.readings[key] = 0.0
            return

        power_factor = rf_power / 800.0
        cf4_flow = state.readings.get("cf4_flow", 0.0)
        sf6_flow = state.readings.get("sf6_flow", 0.0)
        o2_flow = state.readings.get("o2_flow", 0.0)

        # Fluorine signal from CF4 or SF6
        f_source = max(cf4_flow / 80.0, sf6_flow / 45.0, 0.1)
        state.readings["oes_f_703nm"] = (
            5000 * power_factor * f_source + self._rng.normal(0, 50)
        )

        state.readings["oes_o_777nm"] = (
            3000 * power_factor * (o2_flow / 50.0 + 0.2) + self._rng.normal(0, 30)
        )

        state.readings["oes_cf2_252nm"] = (
            4000 * power_factor * max(cf4_flow / 80.0, 0.1)
            + self._rng.normal(0, 40)
        )

        # SiF4 endpoint signal
        if state.phase == ProcessPhase.MAIN_ETCH:
            # Signal is strong during etch, decreases near endpoint
            state.readings["oes_sif4_440nm"] = (
                3500
                * power_factor
                * (1.0 - 0.3 * state.phase_progress)
                + self._rng.normal(0, 35)
            )
        elif state.phase == ProcessPhase.OVER_ETCH:
            # Signal drops: etching through to substrate
            state.readings["oes_sif4_440nm"] = (
                1500 * power_factor + self._rng.normal(0, 30)
            )
        else:
            state.readings["oes_sif4_440nm"] = max(
                0.0, self._rng.normal(0, 5)
            )

        # Clamp all OES to non-negative
        for key in [
            "oes_f_703nm",
            "oes_o_777nm",
            "oes_cf2_252nm",
            "oes_sif4_440nm",
        ]:
            state.readings[key] = max(0.0, state.readings[key])

    def _etch_rate_from_conditions(self, state: ProcessState) -> None:
        """Etch rate derived from power, gas, pressure (simplified Arrhenius)."""
        rf_power = state.readings.get("rf_forward_power", 0.0)
        if rf_power <= 0 or state.phase not in (
            ProcessPhase.MAIN_ETCH,
            ProcessPhase.OVER_ETCH,
        ):
            state.readings["etch_rate"] = 0.0
            return

        pressure = state.readings.get("chamber_pressure", 50.0)
        temp = state.readings.get("wafer_temperature", 25.0)
        base_rate = 250.0
        power_factor = np.sqrt(rf_power / 800.0)
        pressure_factor = (max(pressure, 1.0) / 50.0) ** 0.5
        temp_factor = np.exp(0.02 * (temp - 25.0))
        noise = self._rng.normal(0, 2.0)
        state.readings["etch_rate"] = max(
            0.0, base_rate * power_factor * pressure_factor * temp_factor + noise
        )

    def _turbo_speed_from_pressure(self, state: ProcessState) -> None:
        """Turbo pump speed varies with load."""
        if state.phase == ProcessPhase.VENT:
            state.readings["turbo_pump_speed"] = 0.0
        else:
            pressure = state.readings.get("chamber_pressure", 50.0)
            load_factor = 0.88 + 0.04 * (
                1.0 - min(pressure / 200.0, 1.0)
            )
            noise = self._rng.normal(0, 20)
            state.readings["turbo_pump_speed"] = 55_000.0 * load_factor + noise

    def _wafer_temp_from_chuck_and_plasma(self, state: ProcessState) -> None:
        """Wafer temperature = chuck temp + plasma heating."""
        chuck_temp = state.readings.get("chuck_temperature", 25.0)
        rf_power = state.readings.get("rf_forward_power", 0.0)
        plasma_heating = rf_power * 0.02
        noise = self._rng.normal(0, 0.1)
        state.readings["wafer_temperature"] = chuck_temp + plasma_heating + noise

    def _matching_network_from_conditions(self, state: ProcessState) -> None:
        """Matching network capacitor positions track plasma impedance."""
        rf_power = state.readings.get("rf_forward_power", 0.0)
        if rf_power <= 0:
            state.readings["match_load_cap"] = 50.0
            state.readings["match_tune_cap"] = 50.0
            return

        pressure = state.readings.get("chamber_pressure", 50.0)
        state.readings["match_load_cap"] = (
            45.0 + 10.0 * (pressure / 100.0) + self._rng.normal(0, 0.2)
        )
        state.readings["match_tune_cap"] = (
            55.0 - 5.0 * (rf_power / 1000.0) + self._rng.normal(0, 0.2)
        )

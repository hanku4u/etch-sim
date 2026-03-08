"""Core signal mathematics for generating realistic sensor signals."""

from __future__ import annotations

import numpy as np


class SignalGenerator:
    """Pure-math module for generating realistic sensor signals.

    All signal generation methods are stateless -- they take current state
    and parameters and return new values. State is tracked by the caller
    (SensorModel).
    """

    def __init__(self, rng_seed: int = 42) -> None:
        self._rng = np.random.default_rng(rng_seed)

    def fork(self, extra_seed: int) -> SignalGenerator:
        """Create a new SignalGenerator with a derived seed."""
        gen = SignalGenerator.__new__(SignalGenerator)
        gen._rng = np.random.default_rng(self._rng.integers(0, 2**31) + extra_seed)
        return gen

    def exponential_approach(
        self,
        current: float,
        target: float,
        dt: float,
        time_constant: float,
    ) -> float:
        """First-order exponential approach toward target.

        Models how real sensors/actuators respond: they don't jump
        instantly to a setpoint but approach it with a characteristic
        time constant (e.g., pressure controller, MFC ramp).
        """
        if time_constant <= 0:
            return target
        alpha = 1.0 - np.exp(-dt / time_constant)
        return current + alpha * (target - current)

    def exponential_decay(
        self,
        initial: float,
        floor: float,
        elapsed: float,
        time_constant: float,
    ) -> float:
        """Exponential decay from initial value toward floor.

        Used for pump-down (pressure drops from atmosphere to base)
        and similar natural decay processes.
        """
        return floor + (initial - floor) * np.exp(-elapsed / time_constant)

    def add_noise(
        self,
        value: float,
        std_fraction: float = 0.0,
        std_absolute: float = 0.0,
    ) -> float:
        """Add Gaussian noise combining proportional and absolute components."""
        proportional = abs(value) * std_fraction if std_fraction > 0 else 0.0
        total_std = np.sqrt(proportional**2 + std_absolute**2)
        if total_std <= 0:
            return value
        return value + self._rng.normal(0.0, total_std)

    def add_drift(
        self,
        current_drift: float,
        max_drift_rate: float,
        dt: float,
    ) -> float:
        """Random-walk drift using Ornstein-Uhlenbeck process (mean-reverting)."""
        if max_drift_rate <= 0:
            return 0.0
        theta = 0.1  # Mean reversion rate
        sigma = max_drift_rate * 0.1
        dw = self._rng.normal(0.0, np.sqrt(dt))
        new_drift = current_drift - theta * current_drift * dt + sigma * dw
        return float(np.clip(new_drift, -max_drift_rate * 10, max_drift_rate * 10))

    def ignition_transient(
        self,
        elapsed_in_phase: float,
        duration: float,
        peak_overshoot: float,
    ) -> float:
        """Model the RF ignition transient: a damped oscillation spike.

        During plasma ignition, reflected power spikes, impedance
        fluctuates, then the matching network locks in.
        """
        if duration <= 0:
            return 0.0
        normalized = elapsed_in_phase / duration
        return peak_overshoot * np.exp(-3.0 * normalized) * abs(
            np.sin(2 * np.pi * normalized * 3)
        )

    def clamp(self, value: float, low: float, high: float) -> float:
        """Clamp value to physical sensor bounds."""
        return max(low, min(high, value))

    def quantize(self, value: float, precision: float) -> float:
        """Quantize to sensor resolution (simulates ADC discretization)."""
        if precision <= 0:
            return value
        return round(value / precision) * precision

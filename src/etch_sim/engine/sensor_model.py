"""Per-sensor behavior model."""

from __future__ import annotations

from ..config.defaults import ATMOSPHERE_MTORR, PUMP_DOWN_TAU_S
from ..models.recipe import ProcessPhase
from ..models.sensor import SensorConfig, SensorReading
from .signal_generator import SignalGenerator


class SensorModel:
    """Encapsulates the behavior model for a single sensor.

    Each sensor instance tracks its own current value, drift state,
    and uses the SignalGenerator for the underlying math.
    """

    def __init__(self, config: SensorConfig, signal_gen: SignalGenerator) -> None:
        self._config = config
        self._signal_gen = signal_gen
        self._current_value: float = 0.0
        self._current_drift: float = 0.0
        self._setpoint: float = 0.0

    @property
    def name(self) -> str:
        return self._config.name

    @property
    def config(self) -> SensorConfig:
        return self._config

    @property
    def current_value(self) -> float:
        return self._current_value

    def set_initial_value(self, value: float) -> None:
        self._current_value = value

    def update(
        self,
        dt: float,
        setpoint: float,
        phase: ProcessPhase,
        phase_elapsed: float,
        phase_progress: float,
    ) -> SensorReading:
        """Advance the sensor by one time step.

        1. Move toward setpoint (exponential approach)
        2. Add drift
        3. Add noise
        4. Clamp to physical bounds
        5. Quantize to sensor precision
        """
        self._setpoint = setpoint

        # Step 1: Approach setpoint
        base_value = self._signal_gen.exponential_approach(
            self._current_value,
            setpoint,
            dt,
            self._config.response_time_s,
        )

        # Step 2: Drift
        self._current_drift = self._signal_gen.add_drift(
            self._current_drift,
            self._config.drift_rate,
            dt,
        )
        base_value += self._current_drift

        # Step 3: Noise
        noisy_value = self._signal_gen.add_noise(
            base_value,
            self._config.noise_std_fraction,
            self._config.noise_std_absolute,
        )

        # Step 4: Clamp
        clamped = self._signal_gen.clamp(
            noisy_value, self._config.min_value, self._config.max_value
        )

        # Step 5: Quantize
        final = self._signal_gen.quantize(clamped, self._config.precision)

        self._current_value = final
        return SensorReading(
            sensor_name=self._config.name,
            timestamp_s=0.0,  # Filled by caller
            value=final,
            setpoint=setpoint,
            unit=self._config.unit,
        )

    def reset(self) -> None:
        """Reset for a new wafer."""
        self._current_drift = 0.0


class PressureSensorModel(SensorModel):
    """Pressure sensor with phase-specific behavior.

    During pump-down, pressure follows exponential decay from atmosphere.
    During vent, pressure rises from base to atmosphere.
    Other phases use the default exponential approach to setpoint.
    """

    def update(
        self,
        dt: float,
        setpoint: float,
        phase: ProcessPhase,
        phase_elapsed: float,
        phase_progress: float,
    ) -> SensorReading:
        if phase == ProcessPhase.PUMP_DOWN:
            base_value = self._signal_gen.exponential_decay(
                initial=ATMOSPHERE_MTORR,
                floor=setpoint,
                elapsed=phase_elapsed,
                time_constant=PUMP_DOWN_TAU_S,
            )
            base_value = self._signal_gen.add_noise(
                base_value,
                self._config.noise_std_fraction,
                self._config.noise_std_absolute,
            )
            final = self._signal_gen.clamp(
                base_value, self._config.min_value, self._config.max_value
            )
            final = self._signal_gen.quantize(final, self._config.precision)
            self._current_value = final
            return SensorReading(
                sensor_name=self.name,
                timestamp_s=0.0,
                value=final,
                setpoint=setpoint,
                unit=self._config.unit,
            )

        if phase == ProcessPhase.VENT:
            # Pressure rises from current toward atmosphere
            base_value = self._signal_gen.exponential_decay(
                initial=self._config.min_value,
                floor=ATMOSPHERE_MTORR,
                elapsed=phase_elapsed,
                time_constant=8.0,
            )
            # Invert: we want pressure to RISE
            base_value = ATMOSPHERE_MTORR - (ATMOSPHERE_MTORR - base_value)
            base_value = self._signal_gen.add_noise(
                base_value,
                self._config.noise_std_fraction * 0.1,  # Less noise at atmosphere
                self._config.noise_std_absolute,
            )
            final = self._signal_gen.clamp(
                base_value, self._config.min_value, self._config.max_value
            )
            final = self._signal_gen.quantize(final, self._config.precision)
            self._current_value = final
            return SensorReading(
                sensor_name=self.name,
                timestamp_s=0.0,
                value=final,
                setpoint=setpoint,
                unit=self._config.unit,
            )

        return super().update(dt, setpoint, phase, phase_elapsed, phase_progress)

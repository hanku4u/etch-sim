"""Single etch tool runner -- processes one wafer at a time."""

from __future__ import annotations

import asyncio

from ..config.defaults import ATMOSPHERE_MTORR
from ..config.sensor_registry import CORRELATION_DRIVEN_SENSORS, build_sensor_registry
from ..engine.clock import SimulationClock
from ..engine.correlation import CorrelationEngine
from ..engine.phase_machine import PhaseMachine
from ..engine.sensor_model import PressureSensorModel, SensorModel
from ..engine.signal_generator import SignalGenerator
from ..excursions.excursion_types import ExcursionDefinition
from ..models.process_state import ProcessState
from ..models.recipe import Recipe
from ..models.wafer import Wafer, WaferQuality
from ..output.base import OutputSink
from ..variation.wafer_variation import WaferVariationEngine


class ToolRunner:
    """Runs the etch process for one tool (chamber).

    Each tool has independent sensor models, signal generator,
    and correlation engine.
    """

    def __init__(
        self,
        tool_id: str,
        recipe: Recipe,
        outputs: list[OutputSink],
        tick_rate_hz: float,
        time_scale: float,
        rng_seed: int,
    ) -> None:
        self.tool_id = tool_id
        self._recipe = recipe
        self._outputs = outputs
        self._clock = SimulationClock(tick_rate_hz=tick_rate_hz, time_scale=time_scale)
        self._shutdown = asyncio.Event()

        # Each tool gets its own signal generator with a derived seed
        self._signal_gen = SignalGenerator(rng_seed=rng_seed)
        self._correlation = CorrelationEngine(rng_seed=rng_seed + 500)
        self._variation = WaferVariationEngine()

        # Build sensor models
        registry = build_sensor_registry()
        self._sensors: dict[str, SensorModel] = {}
        for name, config in registry.items():
            if name in CORRELATION_DRIVEN_SENSORS:
                # These sensors are computed by CorrelationEngine
                self._sensors[name] = SensorModel(config, self._signal_gen)
            elif name == "chamber_pressure":
                self._sensors[name] = PressureSensorModel(config, self._signal_gen)
            else:
                self._sensors[name] = SensorModel(config, self._signal_gen)

    def request_shutdown(self) -> None:
        """Signal this tool to stop after current wafer."""
        self._shutdown.set()

    async def process_wafer(
        self,
        wafer: Wafer,
        excursion: ExcursionDefinition | None = None,
    ) -> None:
        """Run one complete wafer process."""
        phase_machine = PhaseMachine(self._recipe)

        # Apply wafer-to-wafer variation
        adjustments = self._variation.compute_duration_adjustments(
            wafer, len(self._recipe.steps)
        )
        phase_machine.set_duration_adjustments(adjustments)

        self._clock.start()
        phase_machine.start(0.0)

        # Reset sensors and set initial conditions
        for sensor in self._sensors.values():
            sensor.reset()
        self._set_initial_conditions()

        for output in self._outputs:
            await output.on_wafer_start(wafer, self.tool_id)

        while not phase_machine.is_complete:
            if self._shutdown.is_set():
                # Graceful: finish this wafer anyway
                pass

            sim_time = await self._clock.wait_next_tick()

            # Check phase transitions
            phase_changed = phase_machine.update(sim_time)
            if phase_changed and phase_machine.is_complete:
                break

            step = phase_machine.current_step
            phase = phase_machine.current_phase
            phase_elapsed = phase_machine.phase_elapsed(sim_time)
            phase_progress = phase_machine.phase_progress(sim_time)

            # Compute setpoints from recipe step with wafer offsets
            setpoints = self._compute_setpoints(step, wafer)

            # Update each independently-driven sensor
            readings: dict[str, float] = {}
            for name, sensor in self._sensors.items():
                if name in CORRELATION_DRIVEN_SENSORS:
                    readings[name] = 0.0  # Placeholder, filled by correlation
                    continue
                sp = setpoints.get(name, 0.0)
                reading = sensor.update(
                    dt=self._clock.dt,
                    setpoint=sp,
                    phase=phase,
                    phase_elapsed=phase_elapsed,
                    phase_progress=phase_progress,
                )
                readings[name] = reading.value

            # Build process state
            state = ProcessState(
                timestamp_s=sim_time,
                phase=phase,
                wafer_id=wafer.wafer_id,
                lot_id=wafer.lot_id,
                tool_id=self.tool_id,
                recipe_name=self._recipe.name,
                readings=readings,
                setpoints=setpoints,
                phase_elapsed_s=phase_elapsed,
                phase_progress=phase_progress,
                wafer_slot=wafer.slot_number,
                wafer_quality=wafer.quality,
                excursion_active=excursion is not None
                and excursion.applies_to_phase(phase),
                excursion_type=wafer.excursion_type,
            )

            # Apply correlations (fills derived sensors)
            self._correlation.apply(state)

            # Apply excursion if active for this phase
            if excursion is not None and excursion.applies_to_phase(phase):
                excursion.apply(state)

            # Emit to all outputs
            for output in self._outputs:
                await output.emit(state)

        for output in self._outputs:
            await output.on_wafer_end(wafer, self.tool_id)

    def _compute_setpoints(self, step, wafer: Wafer) -> dict[str, float]:
        """Extract setpoints from a RecipeStep, with wafer offsets."""
        setpoints = {
            "chamber_pressure": step.pressure_setpoint_mtorr,
            "chuck_temperature": step.chuck_temp_c,
            "he_backside_pressure": step.he_backside_pressure_torr,
            "rf_forward_power": step.rf_settings.source_power_w,
            "rf_bias_power": step.rf_settings.bias_power_w,
            "cf4_flow": step.gas_flows.cf4,
            "o2_flow": step.gas_flows.o2,
            "chf3_flow": step.gas_flows.chf3,
            "ar_flow": step.gas_flows.ar,
            "sf6_flow": step.gas_flows.sf6,
            "he_flow": step.gas_flows.he_backside,
            "esc_voltage": step.esc_voltage_v,
        }
        # Apply wafer-specific offsets (percentage-based)
        for key, offset in wafer.parameter_offsets.items():
            if key in setpoints and setpoints[key] != 0:
                setpoints[key] *= 1.0 + offset
        return setpoints

    def _set_initial_conditions(self) -> None:
        """Set starting values before pump-down."""
        initial: dict[str, float] = {
            "chamber_pressure": ATMOSPHERE_MTORR,
            "chuck_temperature": 25.0,
            "wafer_temperature": 25.0,
            "turbo_pump_speed": 55_000.0,
            "throttle_valve_position": 100.0,
        }
        for name, value in initial.items():
            if name in self._sensors:
                self._sensors[name].set_initial_value(value)

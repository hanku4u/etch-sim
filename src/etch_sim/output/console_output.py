"""Console output sink using Rich for live display."""

from __future__ import annotations

from rich.console import Console
from rich.live import Live
from rich.table import Table

from ..models.process_state import ProcessState
from ..models.wafer import Wafer
from .base import OutputSink


class ConsoleOutputSink(OutputSink):
    """Pretty-prints process state to the terminal using Rich."""

    def __init__(self, refresh_rate: int = 4) -> None:
        self._console = Console()
        self._live: Live | None = None
        self._refresh_rate = refresh_rate
        self._tick_count = 0

    async def initialize(self) -> None:
        self._live = Live(
            console=self._console, refresh_per_second=self._refresh_rate
        )
        self._live.start()

    async def emit(self, state: ProcessState) -> None:
        self._tick_count += 1
        # Only update display every N ticks to avoid overwhelming the terminal
        if self._tick_count % max(1, 5) != 0:
            return
        if self._live is None:
            return
        table = self._build_table(state)
        self._live.update(table)

    async def on_wafer_start(self, wafer: Wafer, tool_id: str) -> None:
        self._console.print(
            f"\n[bold green]>>> {tool_id}: Starting wafer {wafer.wafer_id} "
            f"(slot {wafer.slot_number}, quality={wafer.quality.value})[/]"
        )
        self._tick_count = 0

    async def on_wafer_end(self, wafer: Wafer, tool_id: str) -> None:
        self._console.print(
            f"[bold blue]<<< {tool_id}: Completed wafer {wafer.wafer_id}[/]"
        )

    async def finalize(self) -> None:
        if self._live:
            self._live.stop()

    def _build_table(self, state: ProcessState) -> Table:
        phase_name = state.phase.value.upper().replace("_", " ")
        title = (
            f"[{state.tool_id}] {state.recipe_name} | "
            f"{phase_name} | "
            f"Wafer {state.wafer_id} | "
            f"t={state.timestamp_s:.1f}s | "
            f"Progress: {state.phase_progress:.0%}"
        )
        table = Table(title=title, show_lines=False)
        table.add_column("Sensor", style="cyan", min_width=24)
        table.add_column("Value", justify="right", min_width=12)
        table.add_column("Setpoint", justify="right", style="dim", min_width=12)
        table.add_column("Unit", style="green", min_width=8)

        # Group sensors by category
        groups = {
            "Chamber": ["chamber_pressure", "chuck_temperature", "he_backside_pressure"],
            "RF": ["rf_forward_power", "rf_bias_power", "rf_reflected_power", "dc_bias_voltage"],
            "Gas": ["cf4_flow", "o2_flow", "chf3_flow", "ar_flow", "sf6_flow", "he_flow"],
            "OES": ["oes_f_703nm", "oes_o_777nm", "oes_cf2_252nm", "oes_sif4_440nm"],
            "Process": ["etch_rate", "wafer_temperature", "esc_voltage"],
            "Equipment": ["turbo_pump_speed", "throttle_valve_position", "match_load_cap", "match_tune_cap"],
        }

        for group_name, sensors in groups.items():
            table.add_row(f"[bold yellow]--- {group_name} ---[/]", "", "", "")
            for name in sensors:
                value = state.readings.get(name, 0.0)
                setpoint = state.setpoints.get(name, 0.0)
                # Format based on magnitude
                if abs(value) >= 1000:
                    val_str = f"{value:,.0f}"
                    sp_str = f"{setpoint:,.0f}" if setpoint else ""
                elif abs(value) >= 1:
                    val_str = f"{value:.2f}"
                    sp_str = f"{setpoint:.2f}" if setpoint else ""
                else:
                    val_str = f"{value:.4f}"
                    sp_str = f"{setpoint:.4f}" if setpoint else ""
                table.add_row(name, val_str, sp_str, "")

        if state.excursion_active:
            table.add_row(
                "[bold red]EXCURSION[/]",
                state.excursion_type or "",
                state.wafer_quality.value,
                "",
            )

        return table

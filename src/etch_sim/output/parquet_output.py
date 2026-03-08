"""Parquet file output sink using PyArrow."""

from __future__ import annotations

import time
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from ..models.process_state import ProcessState
from ..models.wafer import Wafer
from .base import OutputSink

# Ordered list of sensor columns for consistent schema
SENSOR_COLUMNS = [
    "chamber_pressure",
    "chuck_temperature",
    "he_backside_pressure",
    "rf_forward_power",
    "rf_bias_power",
    "rf_reflected_power",
    "dc_bias_voltage",
    "cf4_flow",
    "o2_flow",
    "chf3_flow",
    "ar_flow",
    "sf6_flow",
    "he_flow",
    "oes_f_703nm",
    "oes_o_777nm",
    "oes_cf2_252nm",
    "oes_sif4_440nm",
    "etch_rate",
    "wafer_temperature",
    "esc_voltage",
    "turbo_pump_speed",
    "throttle_valve_position",
    "match_load_cap",
    "match_tune_cap",
]

SETPOINT_COLUMNS = [f"{col}_setpoint" for col in SENSOR_COLUMNS]


def _build_schema() -> pa.Schema:
    """Build the PyArrow schema for the Parquet output."""
    fields = [
        pa.field("timestamp", pa.timestamp("ms")),
        pa.field("timestamp_s", pa.float64()),
        pa.field("lot_id", pa.string()),
        pa.field("wafer_id", pa.string()),
        pa.field("tool_id", pa.string()),
        pa.field("wafer_slot", pa.uint8()),
        pa.field("recipe_name", pa.string()),
        pa.field("phase", pa.string()),
        pa.field("phase_elapsed_s", pa.float64()),
        pa.field("phase_progress", pa.float64()),
        pa.field("wafer_quality", pa.string()),
        pa.field("excursion_active", pa.bool_()),
        pa.field("excursion_type", pa.string()),
    ]
    # Sensor reading columns
    for col in SENSOR_COLUMNS:
        fields.append(pa.field(col, pa.float64()))
    # Setpoint columns
    for col in SETPOINT_COLUMNS:
        fields.append(pa.field(col, pa.float64()))
    return pa.schema(fields)


PARQUET_SCHEMA = _build_schema()


class _WaferBuffer:
    """Per-tool-per-wafer row buffer for concurrent safety."""

    __slots__ = ("rows", "start_epoch_ms")

    def __init__(self) -> None:
        self.rows: list[dict] = []
        self.start_epoch_ms: float = 0.0


class ParquetOutputSink(OutputSink):
    """Writes process data to Parquet files, one per wafer.

    Thread/task-safe: uses per-tool buffers so multiple ToolRunners
    can emit concurrently without mixing data.
    """

    def __init__(self, output_dir: Path) -> None:
        self._output_dir = output_dir
        # Keyed by tool_id so concurrent tools don't collide
        self._buffers: dict[str, _WaferBuffer] = {}

    async def initialize(self) -> None:
        self._output_dir.mkdir(parents=True, exist_ok=True)

    async def emit(self, state: ProcessState) -> None:
        buf = self._buffers.get(state.tool_id)
        if buf is None:
            return

        epoch_ms = buf.start_epoch_ms + state.timestamp_s * 1000

        row: dict = {
            "timestamp": int(epoch_ms),
            "timestamp_s": round(state.timestamp_s, 3),
            "lot_id": state.lot_id,
            "wafer_id": state.wafer_id,
            "tool_id": state.tool_id,
            "wafer_slot": state.wafer_slot,
            "recipe_name": state.recipe_name,
            "phase": state.phase.value,
            "phase_elapsed_s": round(state.phase_elapsed_s, 3),
            "phase_progress": round(state.phase_progress, 4),
            "wafer_quality": state.wafer_quality.value,
            "excursion_active": state.excursion_active,
            "excursion_type": state.excursion_type or "",
        }

        for col in SENSOR_COLUMNS:
            row[col] = round(state.readings.get(col, 0.0), 4)
        for col, sp_col in zip(SENSOR_COLUMNS, SETPOINT_COLUMNS):
            row[sp_col] = round(state.setpoints.get(col, 0.0), 4)

        buf.rows.append(row)

    async def on_wafer_start(self, wafer: Wafer, tool_id: str) -> None:
        buf = _WaferBuffer()
        buf.start_epoch_ms = time.time() * 1000
        self._buffers[tool_id] = buf

    async def on_wafer_end(self, wafer: Wafer, tool_id: str) -> None:
        buf = self._buffers.pop(tool_id, None)
        if buf is None or not buf.rows:
            return

        lot_dir = self._output_dir / f"lot_{wafer.lot_id}"
        lot_dir.mkdir(parents=True, exist_ok=True)
        file_path = lot_dir / f"{tool_id}_{wafer.wafer_id}.parquet"

        # Build columnar data from rows
        columns: dict[str, list] = {field.name: [] for field in PARQUET_SCHEMA}
        for row in buf.rows:
            for key in columns:
                columns[key].append(row.get(key, None))

        # Convert timestamp column to proper type
        columns["timestamp"] = pa.array(columns["timestamp"], type=pa.timestamp("ms"))

        table = pa.table(columns, schema=PARQUET_SCHEMA)
        pq.write_table(table, file_path, compression="snappy")

    async def finalize(self) -> None:
        pass

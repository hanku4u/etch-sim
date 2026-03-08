#!/usr/bin/env python3
"""Parquet-to-ClickHouse ingestor for etch-sim data.

Watches a directory for completed Parquet files, inserts them into
ClickHouse, and deletes the files after successful ingestion.

Configuration is via environment variables:
    PARQUET_DIR         Directory to watch (default: /data/parquet)
    CLICKHOUSE_HOST     ClickHouse host (default: clickhouse)
    CLICKHOUSE_PORT     ClickHouse HTTP port (default: 8123)
    CLICKHOUSE_USER     ClickHouse user (default: default)
    CLICKHOUSE_PASSWORD ClickHouse password (default: clickhouse)
    CLICKHOUSE_DATABASE ClickHouse database (default: default)
    POLL_INTERVAL_S     Seconds between directory scans (default: 3)
    FILE_STABLE_S       Seconds a file must be unmodified before processing (default: 2)
"""

from __future__ import annotations

import logging
import os
import signal
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import clickhouse_connect
import pyarrow.parquet as pq

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    stream=sys.stdout,
)
log = logging.getLogger("ingestor")

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
PARQUET_DIR = os.environ.get("PARQUET_DIR", "/data/parquet")
CLICKHOUSE_HOST = os.environ.get("CLICKHOUSE_HOST", "clickhouse")
CLICKHOUSE_PORT = int(os.environ.get("CLICKHOUSE_PORT", "8123"))
CLICKHOUSE_USER = os.environ.get("CLICKHOUSE_USER", "default")
CLICKHOUSE_PASSWORD = os.environ.get("CLICKHOUSE_PASSWORD", "clickhouse")
CLICKHOUSE_DATABASE = os.environ.get("CLICKHOUSE_DATABASE", "default")
POLL_INTERVAL_S = float(os.environ.get("POLL_INTERVAL_S", "3"))
FILE_STABLE_S = float(os.environ.get("FILE_STABLE_S", "2"))

TABLE_NAME = "etch_data"

# ---------------------------------------------------------------------------
# ClickHouse DDL (safety net — also in clickhouse/init.sql)
# ---------------------------------------------------------------------------
CREATE_TABLE_DDL = f"""
CREATE TABLE IF NOT EXISTS {CLICKHOUSE_DATABASE}.{TABLE_NAME}
(
    -- Metadata
    timestamp         DateTime64(3, 'UTC'),
    timestamp_s       Float64,
    lot_id            LowCardinality(String),
    wafer_id          String,
    tool_id           LowCardinality(String),
    wafer_slot        UInt8,
    recipe_name       LowCardinality(String),
    phase             LowCardinality(String),
    phase_elapsed_s   Float64,
    phase_progress    Float64,
    wafer_quality     LowCardinality(String),
    excursion_active  Bool,
    excursion_type    LowCardinality(String),

    -- Sensor readings (24 columns)
    chamber_pressure          Float64,
    chuck_temperature         Float64,
    he_backside_pressure      Float64,
    rf_forward_power          Float64,
    rf_bias_power             Float64,
    rf_reflected_power        Float64,
    dc_bias_voltage           Float64,
    cf4_flow                  Float64,
    o2_flow                   Float64,
    chf3_flow                 Float64,
    ar_flow                   Float64,
    sf6_flow                  Float64,
    he_flow                   Float64,
    oes_f_703nm               Float64,
    oes_o_777nm               Float64,
    oes_cf2_252nm             Float64,
    oes_sif4_440nm            Float64,
    etch_rate                 Float64,
    wafer_temperature         Float64,
    esc_voltage               Float64,
    turbo_pump_speed          Float64,
    throttle_valve_position   Float64,
    match_load_cap            Float64,
    match_tune_cap            Float64,

    -- Setpoints (24 columns)
    chamber_pressure_setpoint          Float64,
    chuck_temperature_setpoint         Float64,
    he_backside_pressure_setpoint      Float64,
    rf_forward_power_setpoint          Float64,
    rf_bias_power_setpoint             Float64,
    rf_reflected_power_setpoint        Float64,
    dc_bias_voltage_setpoint           Float64,
    cf4_flow_setpoint                  Float64,
    o2_flow_setpoint                   Float64,
    chf3_flow_setpoint                 Float64,
    ar_flow_setpoint                   Float64,
    sf6_flow_setpoint                  Float64,
    he_flow_setpoint                   Float64,
    oes_f_703nm_setpoint               Float64,
    oes_o_777nm_setpoint               Float64,
    oes_cf2_252nm_setpoint             Float64,
    oes_sif4_440nm_setpoint            Float64,
    etch_rate_setpoint                 Float64,
    wafer_temperature_setpoint         Float64,
    esc_voltage_setpoint               Float64,
    turbo_pump_speed_setpoint          Float64,
    throttle_valve_position_setpoint   Float64,
    match_load_cap_setpoint            Float64,
    match_tune_cap_setpoint            Float64
)
ENGINE = MergeTree()
ORDER BY (tool_id, timestamp)
TTL timestamp + INTERVAL 12 HOUR DELETE
SETTINGS index_granularity = 8192
"""

# Column order must match the ClickHouse table schema exactly.
COLUMN_NAMES = [
    "timestamp", "timestamp_s",
    "lot_id", "wafer_id", "tool_id", "wafer_slot",
    "recipe_name", "phase", "phase_elapsed_s", "phase_progress",
    "wafer_quality", "excursion_active", "excursion_type",
    # Sensor readings
    "chamber_pressure", "chuck_temperature", "he_backside_pressure",
    "rf_forward_power", "rf_bias_power", "rf_reflected_power",
    "dc_bias_voltage",
    "cf4_flow", "o2_flow", "chf3_flow", "ar_flow", "sf6_flow", "he_flow",
    "oes_f_703nm", "oes_o_777nm", "oes_cf2_252nm", "oes_sif4_440nm",
    "etch_rate", "wafer_temperature", "esc_voltage",
    "turbo_pump_speed", "throttle_valve_position",
    "match_load_cap", "match_tune_cap",
    # Setpoints
    "chamber_pressure_setpoint", "chuck_temperature_setpoint",
    "he_backside_pressure_setpoint",
    "rf_forward_power_setpoint", "rf_bias_power_setpoint",
    "rf_reflected_power_setpoint", "dc_bias_voltage_setpoint",
    "cf4_flow_setpoint", "o2_flow_setpoint", "chf3_flow_setpoint",
    "ar_flow_setpoint", "sf6_flow_setpoint", "he_flow_setpoint",
    "oes_f_703nm_setpoint", "oes_o_777nm_setpoint",
    "oes_cf2_252nm_setpoint", "oes_sif4_440nm_setpoint",
    "etch_rate_setpoint", "wafer_temperature_setpoint",
    "esc_voltage_setpoint",
    "turbo_pump_speed_setpoint", "throttle_valve_position_setpoint",
    "match_load_cap_setpoint", "match_tune_cap_setpoint",
]


# ---------------------------------------------------------------------------
# Shutdown handling
# ---------------------------------------------------------------------------
_shutdown = False


def _handle_signal(signum, frame):
    global _shutdown
    log.info(f"Received signal {signum}, shutting down after current cycle...")
    _shutdown = True


signal.signal(signal.SIGTERM, _handle_signal)
signal.signal(signal.SIGINT, _handle_signal)


# ---------------------------------------------------------------------------
# ClickHouse connection with retry
# ---------------------------------------------------------------------------
def connect_with_retry(max_retries: int = 30, base_delay: float = 2.0):
    """Connect to ClickHouse with exponential backoff."""
    for attempt in range(1, max_retries + 1):
        try:
            client = clickhouse_connect.get_client(
                host=CLICKHOUSE_HOST,
                port=CLICKHOUSE_PORT,
                username=CLICKHOUSE_USER,
                password=CLICKHOUSE_PASSWORD,
                database=CLICKHOUSE_DATABASE,
            )
            # Test the connection
            result = client.query("SELECT 1")
            log.info(f"Connected to ClickHouse at {CLICKHOUSE_HOST}:{CLICKHOUSE_PORT}")
            return client
        except Exception as e:
            delay = min(base_delay * (2 ** (attempt - 1)), 30)
            log.warning(
                f"ClickHouse connection attempt {attempt}/{max_retries} failed: {e}. "
                f"Retrying in {delay:.0f}s..."
            )
            time.sleep(delay)

    log.error("Failed to connect to ClickHouse after all retries. Exiting.")
    sys.exit(1)


# ---------------------------------------------------------------------------
# File ingestion
# ---------------------------------------------------------------------------
def ingest_file(client, fpath: Path) -> int:
    """Read a Parquet file and insert its rows into ClickHouse.

    Returns the number of rows inserted.
    """
    table = pq.read_table(fpath)

    if table.num_rows == 0:
        log.warning(f"Empty file, skipping: {fpath.name}")
        return 0

    # Convert the timestamp column from Arrow timestamp(ms) to Python datetimes
    # that clickhouse-connect can map to DateTime64(3, 'UTC').
    raw_timestamps = table.column("timestamp").to_pylist()
    timestamps = [
        datetime.fromtimestamp(ts / 1000, tz=timezone.utc)
        if isinstance(ts, (int, float))
        else ts
        for ts in raw_timestamps
    ]

    # Build row-oriented data in the exact column order ClickHouse expects
    rows = []
    num_rows = table.num_rows
    # Pre-extract all columns as Python lists for speed
    col_data = {}
    for col_name in COLUMN_NAMES:
        if col_name == "timestamp":
            col_data[col_name] = timestamps
        else:
            col_data[col_name] = table.column(col_name).to_pylist()

    for i in range(num_rows):
        row = [col_data[col][i] for col in COLUMN_NAMES]
        rows.append(row)

    client.insert(
        TABLE_NAME,
        data=rows,
        column_names=COLUMN_NAMES,
    )

    return num_rows


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------
def main():
    log.info("=" * 60)
    log.info("etch-sim Parquet → ClickHouse Ingestor")
    log.info(f"  Parquet dir:    {PARQUET_DIR}")
    log.info(f"  ClickHouse:     {CLICKHOUSE_HOST}:{CLICKHOUSE_PORT}")
    log.info(f"  Database/Table: {CLICKHOUSE_DATABASE}.{TABLE_NAME}")
    log.info(f"  Poll interval:  {POLL_INTERVAL_S}s")
    log.info(f"  File stable:    {FILE_STABLE_S}s")
    log.info("=" * 60)

    # Connect to ClickHouse
    client = connect_with_retry()

    # Ensure table exists (safety net)
    try:
        client.command(CREATE_TABLE_DDL)
        log.info(f"Table {CLICKHOUSE_DATABASE}.{TABLE_NAME} ready (created or already exists)")
    except Exception as e:
        log.error(f"Failed to create table: {e}")
        sys.exit(1)

    parquet_dir = Path(PARQUET_DIR)
    total_files = 0
    total_rows = 0

    while not _shutdown:
        try:
            # Find all Parquet files recursively
            parquet_files = sorted(parquet_dir.rglob("*.parquet"))

            for fpath in parquet_files:
                if _shutdown:
                    break

                # Skip files still being written (modified within FILE_STABLE_S)
                try:
                    mtime = fpath.stat().st_mtime
                except FileNotFoundError:
                    continue  # File was deleted between glob and stat

                if time.time() - mtime < FILE_STABLE_S:
                    continue

                # Ingest the file
                try:
                    rows = ingest_file(client, fpath)
                    total_files += 1
                    total_rows += rows
                    log.info(
                        f"Ingested {fpath.name}: {rows} rows "
                        f"(total: {total_files} files, {total_rows:,} rows)"
                    )

                    # Delete the file after successful ingestion
                    fpath.unlink()

                    # Clean up empty lot directories
                    parent = fpath.parent
                    if parent != parquet_dir and not any(parent.iterdir()):
                        parent.rmdir()
                        log.debug(f"Removed empty directory: {parent.name}")

                except Exception as e:
                    log.error(f"Failed to ingest {fpath.name}: {e}")
                    # Don't delete — will retry on next cycle

        except Exception as e:
            log.error(f"Error during scan cycle: {e}")

        # Wait before next scan
        if not _shutdown:
            time.sleep(POLL_INTERVAL_S)

    log.info(
        f"Shutting down. Ingested {total_files} files, {total_rows:,} rows total."
    )


if __name__ == "__main__":
    main()

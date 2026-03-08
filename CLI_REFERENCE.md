# etch-sim CLI Reference

```
etch-sim <recipe> [options]
```

## Required Argument

| Argument | Type | Description |
|----------|------|-------------|
| `recipe` | path | Path to a YAML recipe file that defines the etch process. Three recipes are included: `recipes/oxide_etch.yaml`, `recipes/silicon_etch.yaml`, and `recipes/poly_etch.yaml`. Each recipe specifies gas flows, RF power, chamber pressure, and step durations for all 7 process phases (pump-down, gas stabilization, plasma ignition, main etch, over-etch, pump/purge, vent). |

## Output Options

| Argument | Type | Default | Description |
|----------|------|---------|-------------|
| `-o`, `--output-dir` | path | `./output` | Directory where Parquet files are written. Created automatically if it doesn't exist. Files are organized as `output/lot_<lot_id>/<tool_id>_<wafer_id>.parquet`. |
| `--format` | choice | `parquet` | Output destination. **`parquet`** writes one Parquet file per wafer (61-column wide table for DuckLake/ClickHouse/Grafana). **`console`** shows a live-updating Rich table in the terminal. **`both`** does both simultaneously. |

## Simulation Scale

| Argument | Type | Default | Description |
|----------|------|---------|-------------|
| `--tools` | int | `1` | Number of etch chambers to simulate concurrently. Each tool runs as an independent async task with its own sensor states, pulling wafers from a shared queue. Tool IDs are auto-assigned as `TOOL-01`, `TOOL-02`, etc. |
| `--tick-rate` | float | `10.0` | Sampling frequency in Hz. At 10 Hz, each sensor produces 10 readings per second. A typical ~5-minute etch generates ~3,000 rows per wafer. Higher values produce finer-grained traces; lower values produce less data. |
| `--time-scale` | float | `1.0` | Time acceleration factor. `1.0` = real-time (a 5-minute etch takes 5 real minutes). `50.0` = that same etch completes in ~6 seconds of wall-clock time. Timestamps in the output always reflect simulated time, not wall-clock time. |

## Run Duration

| Argument | Type | Default | Description |
|----------|------|---------|-------------|
| `--continuous` | flag | off | Run indefinitely, generating lot after lot until you press **Ctrl+C**. Graceful shutdown finishes the current wafer before exiting; press Ctrl+C a second time to force-quit. When set, `--lots` is ignored. |
| `--lots` | int | `1` | Number of lots to process before the simulator exits. Ignored when `--continuous` is set. |

## Lot & Wafer Configuration

| Argument | Type | Default | Description |
|----------|------|---------|-------------|
| `--wafers` | int | `25` | Number of wafers in each lot. Standard semiconductor lot size is 25. After all wafers in a lot are processed, the next lot begins with an incremented lot ID. |
| `--lot-id` | string | `LOT` | Prefix for auto-generated lot IDs. Lots are numbered sequentially: `LOT001`, `LOT002`, etc. Set to `BATCH` to get `BATCH001`, `BATCH002`, etc. |

## Anomaly Injection

| Argument | Type | Default | Description |
|----------|------|---------|-------------|
| `--excursion-rate` | float | `0.08` | Fraction of wafers that receive correlated multi-sensor anomalies (0.0 to 1.0). At 0.08, roughly 1 in 12 wafers gets an excursion. Six excursion types are randomly assigned: gas delivery drift, RF match instability, temperature excursion, pressure spike, endpoint miss, and partial plasma extinction. Affected wafers are classified as MARGINAL, OUT_OF_SPEC, or SCRAP based on severity. |

## Reproducibility

| Argument | Type | Default | Description |
|----------|------|---------|-------------|
| `--seed` | int | `42` | Random seed for NumPy's RNG. The same seed produces identical runs (noise, excursions, wafer-to-wafer variation). Change to get a different random sequence. |

## Examples

```bash
# Quick test: 1 lot of 25 wafers, Parquet output, real-time
etch-sim recipes/oxide_etch.yaml

# Fast data generation: 3 lots, 50x speed, 4 tools
etch-sim recipes/silicon_etch.yaml --lots 3 --tools 4 --time-scale 50

# Run forever until Ctrl+C, high excursion rate for testing
etch-sim recipes/poly_etch.yaml --continuous --tools 2 --time-scale 50 --excursion-rate 0.20

# Console demo: small lot, accelerated
etch-sim recipes/oxide_etch.yaml --format console --wafers 5 --time-scale 10

# High-fidelity capture: 100 Hz sampling, both outputs
etch-sim recipes/oxide_etch.yaml --format both --tick-rate 100 --time-scale 1

# Custom lot prefix and seed
etch-sim recipes/silicon_etch.yaml --lot-id RUN --seed 12345 --lots 5
```

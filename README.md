# etch-sim

A Python simulator that generates realistic semiconductor plasma etch process data in real time. Designed to produce high-fidelity time-series sensor data for testing data pipelines, dashboards, and analytics workflows.

The simulator models a complete plasma etch chamber with 24 correlated sensors, physics-based signal generation, 7 process phases, and configurable multi-sensor anomaly injection. Output is written to Parquet files suitable for ingestion into DuckLake, ClickHouse, Grafana, or any columnar analytics stack.

## Features

- **24 correlated sensors** across 6 categories (chamber environment, RF power, gas delivery, OES, wafer, equipment)
- **7 process phases** per wafer: pump-down, gas stabilization, plasma ignition, main etch, over-etch, pump/purge, vent
- **3 etch recipes** included: oxide etch (CF4/CHF3/Ar), silicon etch (SF6/O2/Ar), polysilicon etch (CF4/O2/Ar)
- **Physics-based correlations** between sensors (throttle valve tracks pressure, DC bias follows RF power, OES tracks plasma state, etch rate follows Arrhenius model)
- **6 correlated excursion types** that perturb multiple sensors simultaneously to simulate realistic fault conditions
- **Wafer-to-wafer variation** with systematic lot trends and random scatter
- **Multi-tool concurrency** via asyncio — simulate 1 to N etch chambers processing wafers in parallel
- **Configurable output**: Parquet files, live console display, or both
- **Continuous or bounded operation**: run a fixed number of lots or run indefinitely until Ctrl+C

## Installation

Requires Python 3.11 or later.

```bash
# Clone and install in development mode
git clone https://github.com/YOUR_USERNAME/etch-sim.git
cd etch-sim
pip install -e .
```

### Dependencies

| Package | Purpose |
|---------|---------|
| numpy | Signal generation, noise, random number generation |
| pyyaml | Recipe file parsing |
| pyarrow | Parquet file output |
| pydantic | Data validation (models) |
| rich | Live console display |

## Quick Start

```bash
# Run one lot of 25 wafers (default), Parquet output, real-time speed
etch-sim recipes/oxide_etch.yaml

# Fast data generation: 50x speed, 2 tools, 3 lots
etch-sim recipes/oxide_etch.yaml --lots 3 --tools 2 --time-scale 50

# Run continuously until Ctrl+C
etch-sim recipes/silicon_etch.yaml --continuous --tools 4 --time-scale 50

# Live console display for demos
etch-sim recipes/poly_etch.yaml --format console --wafers 5 --time-scale 10
```

## CLI Reference

```
etch-sim <recipe> [options]
```

### Required

| Argument | Description |
|----------|-------------|
| `recipe` | Path to a YAML recipe file. Three are included: `recipes/oxide_etch.yaml`, `recipes/silicon_etch.yaml`, `recipes/poly_etch.yaml`. |

### Options

| Argument | Type | Default | Description |
|----------|------|---------|-------------|
| `-o`, `--output-dir` | path | `./output` | Directory for Parquet files. Created automatically. |
| `--format` | choice | `parquet` | `parquet`, `console`, or `both`. |
| `--tools` | int | `1` | Number of etch chambers to simulate concurrently. |
| `--tick-rate` | float | `10.0` | Sampling frequency in Hz (samples per second). |
| `--time-scale` | float | `1.0` | Time acceleration factor. `1.0` = real-time, `50.0` = 50x faster. |
| `--continuous` | flag | off | Run indefinitely until Ctrl+C. Overrides `--lots`. |
| `--lots` | int | `1` | Number of lots to process before exiting. Ignored with `--continuous`. |
| `--wafers` | int | `25` | Number of wafers per lot. |
| `--lot-id` | string | `LOT` | Lot ID prefix. Auto-increments: `LOT001`, `LOT002`, etc. |
| `--excursion-rate` | float | `0.08` | Fraction of wafers with anomalies (0.0 to 1.0). |
| `--seed` | int | `42` | Random seed for reproducibility. |

## Output Format

### File Structure

Each wafer produces one Parquet file. Files are organized by lot:

```
output/
  lot_LOT001/
    TOOL-01_LOT001-W01.parquet
    TOOL-01_LOT001-W02.parquet
    ...
  lot_LOT002/
    TOOL-01_LOT002-W01.parquet
    ...
```

### What Each File Contains

A single Parquet file represents **one wafer's complete journey through one etch chamber** — from pump-down to vent. Every row is a sensor snapshot at the configured sample rate (default 10 Hz). A typical 5-minute etch process produces approximately 3,000 rows per wafer.

Each file contains:

- **Full process lifecycle**: every row is tagged with the current `phase` (`pump_down`, `gas_stabilization`, `plasma_ignition`, `main_etch`, `over_etch`, `pump_purge`, `vent`), along with `phase_elapsed_s` and `phase_progress` (0.0 to 1.0).
- **24 sensor readings and 24 setpoints**: 48 numeric columns covering all monitored parameters plus their target values.
- **Quality and excursion metadata**: `wafer_quality` (GOOD, MARGINAL, OUT_OF_SPEC, SCRAP), `excursion_active` (boolean), and `excursion_type` on every row.
- **Two timestamp formats**: `timestamp` (absolute epoch milliseconds) and `timestamp_s` (seconds elapsed since wafer process began).
- **Full traceability**: `lot_id`, `wafer_id`, `wafer_slot`, `tool_id`, and `recipe_name` on every row.

### Schema (61 columns)

| Column | Type | Description |
|--------|------|-------------|
| `timestamp` | timestamp(ms) | Absolute epoch timestamp |
| `timestamp_s` | float64 | Seconds since wafer process start |
| `lot_id` | string | Lot identifier (e.g., `LOT001`) |
| `wafer_id` | string | Wafer identifier (e.g., `LOT001-W03`) |
| `tool_id` | string | Chamber identifier (e.g., `TOOL-01`) |
| `wafer_slot` | uint8 | Slot position within the lot (1-25) |
| `recipe_name` | string | Recipe name from YAML file |
| `phase` | string | Current process phase |
| `phase_elapsed_s` | float64 | Time elapsed in current phase |
| `phase_progress` | float64 | Fraction complete in current phase (0.0-1.0) |
| `wafer_quality` | string | Quality classification |
| `excursion_active` | bool | Whether an anomaly is active at this tick |
| `excursion_type` | string | Anomaly type if assigned, else empty |
| `chamber_pressure` | float64 | Chamber pressure (mTorr) |
| `chuck_temperature` | float64 | Electrostatic chuck temperature (degC) |
| `he_backside_pressure` | float64 | Helium backside cooling pressure (Torr) |
| `rf_forward_power` | float64 | RF source forward power (W) |
| `rf_bias_power` | float64 | RF bias power (W) |
| `rf_reflected_power` | float64 | RF reflected power (W) |
| `dc_bias_voltage` | float64 | DC self-bias voltage (V) |
| `cf4_flow` | float64 | CF4 mass flow (sccm) |
| `o2_flow` | float64 | O2 mass flow (sccm) |
| `chf3_flow` | float64 | CHF3 mass flow (sccm) |
| `ar_flow` | float64 | Argon mass flow (sccm) |
| `sf6_flow` | float64 | SF6 mass flow (sccm) |
| `he_flow` | float64 | Helium mass flow (sccm) |
| `oes_f_703nm` | float64 | OES fluorine emission at 703nm (a.u.) |
| `oes_o_777nm` | float64 | OES oxygen emission at 777nm (a.u.) |
| `oes_cf2_252nm` | float64 | OES CF2 emission at 252nm (a.u.) |
| `oes_sif4_440nm` | float64 | OES SiF4 emission at 440nm (a.u.) |
| `etch_rate` | float64 | Derived etch rate (nm/min) |
| `wafer_temperature` | float64 | Wafer surface temperature (degC) |
| `esc_voltage` | float64 | Electrostatic chuck voltage (V) |
| `turbo_pump_speed` | float64 | Turbo pump speed (RPM) |
| `throttle_valve_position` | float64 | Throttle valve position (%) |
| `match_load_cap` | float64 | Matching network load capacitor (%) |
| `match_tune_cap` | float64 | Matching network tune capacitor (%) |
| `*_setpoint` | float64 | Target value for each sensor (24 columns) |

## Process Phases

Each wafer passes through 7 sequential phases that model the complete etch chamber lifecycle:

| Phase | Description | Key Sensor Activity |
|-------|-------------|---------------------|
| **pump_down** | Evacuate chamber from atmosphere (~760 Torr) to base pressure (~2 mTorr) | Pressure decays exponentially; turbo pump at full speed; throttle valve fully open |
| **gas_stabilization** | Flow process gases and stabilize chamber pressure at recipe setpoint | MFC flows ramp to setpoints; pressure settles; He backside cooling engages; ESC clamps wafer |
| **plasma_ignition** | Strike the plasma by applying RF power | RF power ramps on; reflected power spikes then drops as plasma strikes; OES signals appear; DC bias develops |
| **main_etch** | Primary etch step with endpoint detection | All sensors at steady state with normal variation; OES SiF4 signal tracks etch progress and decreases toward endpoint |
| **over_etch** | Continue etching past endpoint to ensure complete clearing | Reduced RF power; OES SiF4 drops significantly; etch rate continues |
| **pump_purge** | Evacuate process gases from chamber | RF power off; gas flows stop; OES signals go to zero; pressure drops to base |
| **vent** | Return chamber to atmosphere for wafer transfer | Pressure rises to atmosphere; turbo pump spins down; throttle valve closes |

## Sensor Categories

### Chamber Environment (3 sensors)
- **chamber_pressure** (mTorr) — Main process pressure, controlled by throttle valve
- **chuck_temperature** (degC) — Electrostatic chuck temperature, slow thermal response
- **he_backside_pressure** (Torr) — Helium backside cooling pressure for wafer thermal contact

### RF Power System (4 sensors)
- **rf_forward_power** (W) — Source power delivered to plasma
- **rf_bias_power** (W) — Bias power for ion energy control
- **rf_reflected_power** (W) — Power reflected back from plasma (correlated: derived from forward power and matching state)
- **dc_bias_voltage** (V) — Self-bias voltage on wafer (correlated: derived from bias power and pressure)

### Gas Delivery / Mass Flow Controllers (6 sensors)
- **cf4_flow**, **o2_flow**, **chf3_flow**, **ar_flow**, **sf6_flow**, **he_flow** (sccm) — Individual gas flow rates controlled by mass flow controllers

### Optical Emission Spectroscopy (4 sensors)
All OES signals are correlated — derived from RF power, gas flows, and etch progress:
- **oes_f_703nm** (a.u.) — Fluorine radical emission
- **oes_o_777nm** (a.u.) — Oxygen radical emission
- **oes_cf2_252nm** (a.u.) — CF2 fragment emission
- **oes_sif4_440nm** (a.u.) — SiF4 etch product emission (primary endpoint signal)

### Wafer & Derived (3 sensors)
- **etch_rate** (nm/min) — Derived from Arrhenius model using power, pressure, and temperature
- **wafer_temperature** (degC) — Derived from chuck temperature plus plasma heating
- **esc_voltage** (V) — Electrostatic chuck clamping voltage

### Equipment (4 sensors)
All correlated — derived from process conditions:
- **turbo_pump_speed** (RPM) — Varies with pressure load
- **throttle_valve_position** (%) — Tracks pressure control loop
- **match_load_cap** (%) — Matching network load capacitor position
- **match_tune_cap** (%) — Matching network tune capacitor position

## Inter-Sensor Correlations

The simulator enforces 8 physics-based correlations so sensors behave as a coherent system:

| Correlation | Relationship |
|-------------|-------------|
| Pressure ↔ Throttle Valve | Throttle valve adjusts to maintain pressure setpoint |
| RF Reflected ↔ Forward Power | Reflected is <5% of forward when matched; spikes during ignition |
| DC Bias ↔ RF Bias Power | V_dc ~ -k * sqrt(P_bias), modulated by pressure |
| OES ↔ Plasma Conditions | All 4 OES signals derived from RF power, gas flows, etch progress |
| Etch Rate ↔ Process Conditions | Arrhenius model: f(RF power, pressure, temperature) |
| Turbo Pump Speed ↔ Pressure | Speed varies with vacuum load |
| Wafer Temp ↔ Chuck + Plasma | Wafer temp = chuck temp + plasma heating contribution |
| Match Network ↔ Plasma Impedance | Load and tune caps track plasma impedance changes |

## Excursion Types

When enabled (default 8% of wafers), the simulator injects correlated multi-sensor anomalies. Each excursion affects multiple related sensors simultaneously, producing realistic fault signatures. Affected wafers are classified by severity as MARGINAL, OUT_OF_SPEC, or SCRAP.

| Excursion | Active Phases | Sensors Affected |
|-----------|--------------|------------------|
| **Gas Delivery Drift** | main_etch, over_etch | 1-3 MFC flows drift 5-15% from setpoint; pressure shifts as a cascading effect |
| **RF Match Instability** | main_etch, over_etch | Reflected power oscillates (10-30% of forward); match caps hunt; DC bias becomes unstable; forward power drops slightly |
| **Temperature Excursion** | main_etch | He backside pressure drops (simulating a leak); wafer temperature rises 10-30 degC; etch rate increases due to Arrhenius temperature dependence |
| **Pressure Spike** | gas_stabilization, main_etch, over_etch | Periodic pressure spikes with exponential decay; throttle valve compensates; turbo pump speed increases |
| **Endpoint Miss** | over_etch | OES SiF4 signal remains elevated instead of dropping; other OES signals shift; etch rate higher than expected (over-etching) |
| **Partial Plasma Extinction** | main_etch | Intermittent RF power and OES collapse; reflected power spikes; etch rate drops during instability windows |

## Wafer-to-Wafer Variation

Even "good" wafers are not identical. The simulator applies two sources of variation:

- **Systematic lot trends**: parameters drift linearly from first wafer to last (simulating chamber conditioning effects)
- **Random scatter**: per-wafer Gaussian offsets on pressure (0.5%), RF power (0.3%), gas flows (0.8%), and chuck temperature (0.2%)

Step durations also vary slightly (Gaussian, +/- ~1.2s) to simulate incoming film thickness variation.

## Recipes

Three YAML recipe files are included. Each defines gas chemistry, RF power levels, pressure setpoints, and step durations for all 7 phases.

| Recipe | Chemistry | Pressure | Source Power | Bias Power | Main Etch Duration |
|--------|-----------|----------|-------------|------------|-------------------|
| **Oxide Etch** | CF4 / CHF3 / Ar | 50 mTorr | 800 W | 200 W | 120 s |
| **Silicon Etch** | SF6 / O2 / Ar | 30 mTorr | 600 W | 100 W | 90 s |
| **Poly Etch** | CF4 / O2 / Ar | 40 mTorr | 500 W | 150 W | 60 s |

### Custom Recipes

Create a YAML file following the structure in `recipes/oxide_etch.yaml`. Each recipe defines:

```yaml
name: "Recipe Name"
description: "Description"
wafer_type: "silicon"
target_etch_depth_nm: 500.0

steps:
  - phase: pump_down
    duration_s: 45.0
    pressure_setpoint_mtorr: 2.0
    chuck_temp_c: 25.0

  - phase: gas_stabilization
    duration_s: 15.0
    pressure_setpoint_mtorr: 50.0
    gas_flows:
      cf4: 80.0
      chf3: 40.0
      ar: 100.0
    # ... additional settings

  # ... remaining phases
```

## Signal Generation

Each independently-driven sensor follows this update pipeline per tick:

1. **Exponential approach** toward the current setpoint (configurable time constant per sensor)
2. **Ornstein-Uhlenbeck drift** for realistic low-frequency wandering
3. **Gaussian noise** (proportional component + absolute component)
4. **Clamping** to physical min/max bounds
5. **ADC quantization** to sensor precision

Correlation-driven sensors (12 of 24) skip steps 1-2 and are instead computed by the CorrelationEngine from the physics relationships described above, then receive noise and clamping.

## Project Structure

```
etch-sim/
  pyproject.toml
  recipes/
    oxide_etch.yaml
    silicon_etch.yaml
    poly_etch.yaml
  src/etch_sim/
    __init__.py
    __main__.py
    cli.py                          # CLI argument parsing and entry point
    config/
      defaults.py                   # Physical constants and defaults
      recipe_loader.py              # YAML recipe parser
      sensor_registry.py            # 24 sensor definitions with physical parameters
    engine/
      clock.py                      # Asyncio simulation clock with time scaling
      correlation.py                # Inter-sensor physics correlations
      phase_machine.py              # Linear state machine for process phases
      sensor_model.py               # Per-sensor signal generation pipeline
      signal_generator.py           # Math primitives (exponential approach, OU drift, noise)
      simulator.py                  # Top-level orchestrator (multi-tool, lot management)
      tool_runner.py                # Single chamber: processes one wafer at a time
    excursions/
      excursion_manager.py          # Probabilistic excursion assignment
      excursion_types.py            # 6 excursion definitions and applier functions
    models/
      process_state.py              # Complete snapshot of all sensors at one tick
      recipe.py                     # Recipe, RecipeStep, ProcessPhase data models
      sensor.py                     # SensorConfig and SensorReading
      wafer.py                      # Wafer, Lot, WaferQuality
    output/
      base.py                       # Abstract OutputSink interface
      console_output.py             # Rich live-display output
      parquet_output.py             # Parquet file writer (one file per wafer)
    variation/
      wafer_variation.py            # Wafer-to-wafer and lot-level variation
```

## Intended Data Pipeline

```
etch-sim (Parquet files)
    |
    v
DuckLake / DuckDB (catalog + query)
    |
    v
ClickHouse (time-series storage)
    |
    v
Grafana (dashboards + alerting)
```

## License

MIT

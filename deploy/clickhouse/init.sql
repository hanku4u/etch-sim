-- ClickHouse table for etch-sim sensor data
-- MergeTree with 12-hour TTL on the data timestamp column
-- Automatically deletes rows older than 12 hours during background merges

CREATE TABLE IF NOT EXISTS default.etch_data
(
    -- Metadata (13 columns)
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
SETTINGS index_granularity = 8192;

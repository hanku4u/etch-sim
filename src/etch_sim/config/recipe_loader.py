"""YAML recipe file parser."""

from __future__ import annotations

from pathlib import Path

import yaml

from ..models.recipe import GasFlows, ProcessPhase, Recipe, RecipeStep, RFSettings


def load_recipe(path: Path) -> Recipe:
    """Load a YAML recipe file and return a Recipe object."""
    with open(path) as f:
        data = yaml.safe_load(f)

    steps = []
    for step_data in data["steps"]:
        gas_data = step_data.get("gas_flows", {})
        rf_data = step_data.get("rf_settings", {})

        gas_flows = GasFlows(
            cf4=gas_data.get("cf4", 0.0),
            o2=gas_data.get("o2", 0.0),
            chf3=gas_data.get("chf3", 0.0),
            ar=gas_data.get("ar", 0.0),
            sf6=gas_data.get("sf6", 0.0),
            he_backside=gas_data.get("he_backside", 0.0),
        )

        rf_settings = RFSettings(
            source_power_w=rf_data.get("source_power_w", 0.0),
            bias_power_w=rf_data.get("bias_power_w", 0.0),
            frequency_mhz=rf_data.get("frequency_mhz", 13.56),
        )

        steps.append(
            RecipeStep(
                phase=ProcessPhase(step_data["phase"]),
                duration_s=step_data["duration_s"],
                duration_tolerance_s=step_data.get("duration_tolerance_s", 0.0),
                pressure_setpoint_mtorr=step_data.get("pressure_setpoint_mtorr", 0.0),
                gas_flows=gas_flows,
                rf_settings=rf_settings,
                esc_voltage_v=step_data.get("esc_voltage_v", 0.0),
                he_backside_pressure_torr=step_data.get(
                    "he_backside_pressure_torr", 0.0
                ),
                chuck_temp_c=step_data.get("chuck_temp_c", 20.0),
                endpoint_detection=step_data.get("endpoint_detection", False),
            )
        )

    return Recipe(
        name=data["name"],
        description=data.get("description", ""),
        steps=steps,
        wafer_type=data.get("wafer_type", "silicon"),
        target_etch_depth_nm=data.get("target_etch_depth_nm", 0.0),
    )

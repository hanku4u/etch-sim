"""Wafer-to-wafer and lot-level variation generation."""

from __future__ import annotations

import numpy as np

from ..models.wafer import Lot, Wafer


class WaferVariationEngine:
    """Generates realistic wafer-to-wafer and lot-level variations.

    Sources of variation in real fabs:
    - Incoming film thickness (affects etch time)
    - Chamber conditioning state changes across a lot
    - Gas delivery system drift
    - ESC surface degradation
    """

    # Parameters that vary wafer-to-wafer and their typical % variation
    VARIABLE_PARAMS: dict[str, float] = {
        "chamber_pressure": 0.005,
        "rf_forward_power": 0.003,
        "rf_bias_power": 0.003,
        "cf4_flow": 0.008,
        "o2_flow": 0.008,
        "chf3_flow": 0.008,
        "ar_flow": 0.008,
        "sf6_flow": 0.008,
        "chuck_temperature": 0.002,
    }

    def generate_lot(
        self,
        lot_id: str,
        num_wafers: int = 25,
        base_seed: int = 42,
    ) -> Lot:
        """Generate a lot with realistic wafer-to-wafer variation."""
        wafers = []

        for slot in range(1, num_wafers + 1):
            wafer_seed = base_seed + slot
            wafer_rng = np.random.default_rng(wafer_seed)

            offsets: dict[str, float] = {}
            for param, pct_variation in self.VARIABLE_PARAMS.items():
                # Systematic trend (first-to-last wafer drift) + random scatter
                systematic = (slot / num_wafers - 0.5) * pct_variation * 0.3
                random_offset = wafer_rng.normal(0, pct_variation)
                offsets[param] = systematic + random_offset

            wafers.append(
                Wafer(
                    wafer_id=f"{lot_id}-W{slot:02d}",
                    slot_number=slot,
                    lot_id=lot_id,
                    variation_seed=wafer_seed,
                    parameter_offsets=offsets,
                )
            )

        return Lot(lot_id=lot_id, wafers=wafers)

    def compute_duration_adjustments(
        self, wafer: Wafer, num_steps: int
    ) -> dict[int, float]:
        """Compute per-step duration adjustments for a wafer."""
        rng = np.random.default_rng(wafer.variation_seed)
        adjustments: dict[int, float] = {}
        for i in range(num_steps):
            # Small duration variation: +/- up to 2 seconds
            adjustments[i] = float(rng.normal(0, 0.6))
        return adjustments

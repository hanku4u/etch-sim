"""Excursion manager: decides which wafers get excursions."""

from __future__ import annotations

import numpy as np

from ..models.wafer import Wafer, WaferQuality
from .excursion_types import ExcursionDefinition, ExcursionType


class ExcursionManager:
    """Probabilistically assigns excursion scenarios to wafers.

    Called before processing each wafer to determine if it should
    have an excursion and what type.
    """

    # Relative probability weights for each excursion type
    EXCURSION_WEIGHTS: dict[ExcursionType, float] = {
        ExcursionType.GAS_DELIVERY_DRIFT: 0.25,
        ExcursionType.RF_MATCH_INSTABILITY: 0.20,
        ExcursionType.TEMPERATURE_EXCURSION: 0.15,
        ExcursionType.PRESSURE_SPIKE: 0.20,
        ExcursionType.ENDPOINT_MISS: 0.10,
        ExcursionType.PARTIAL_PLASMA_EXTINCTION: 0.10,
    }

    def __init__(
        self,
        excursion_rate: float = 0.08,
        rng_seed: int = 42,
    ) -> None:
        self._excursion_rate = excursion_rate
        self._rng = np.random.default_rng(rng_seed)

    def assign_excursion(
        self, wafer: Wafer
    ) -> ExcursionDefinition | None:
        """Decide if a wafer gets an excursion, and which type.

        Returns None for good wafers, or an ExcursionDefinition
        describing the anomaly pattern.
        """
        if self._rng.random() >= self._excursion_rate:
            return None

        # Pick excursion type by weighted random choice
        types = list(self.EXCURSION_WEIGHTS.keys())
        weights = np.array(list(self.EXCURSION_WEIGHTS.values()))
        weights = weights / weights.sum()
        excursion_type = self._rng.choice(types, p=weights)

        # Severity: 0.3-1.0 range. Higher severity = more likely scrap
        severity = float(self._rng.uniform(0.3, 1.0))

        # Assign quality based on severity
        if severity > 0.75:
            wafer.quality = WaferQuality.SCRAP
        elif severity > 0.5:
            wafer.quality = WaferQuality.OUT_OF_SPEC
        else:
            wafer.quality = WaferQuality.MARGINAL

        wafer.excursion_type = excursion_type.value

        return ExcursionDefinition(
            excursion_type=excursion_type,
            severity=severity,
            rng_seed=wafer.variation_seed + 1000,
        )

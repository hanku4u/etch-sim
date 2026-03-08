"""Process state snapshot data model."""

from __future__ import annotations

from dataclasses import dataclass, field

from .recipe import ProcessPhase
from .wafer import WaferQuality


@dataclass
class ProcessState:
    """Complete snapshot of all process parameters at one instant."""

    timestamp_s: float
    phase: ProcessPhase
    wafer_id: str
    lot_id: str
    tool_id: str
    recipe_name: str
    readings: dict[str, float] = field(default_factory=dict)
    setpoints: dict[str, float] = field(default_factory=dict)
    phase_elapsed_s: float = 0.0
    phase_progress: float = 0.0
    wafer_slot: int = 0
    wafer_quality: WaferQuality = WaferQuality.GOOD
    excursion_active: bool = False
    excursion_type: str | None = None

"""Wafer and lot data models."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class WaferQuality(Enum):
    """Quality classification assigned to a wafer after processing."""

    GOOD = "good"
    MARGINAL = "marginal"
    OUT_OF_SPEC = "out_of_spec"
    SCRAP = "scrap"


@dataclass
class Wafer:
    """Represents a single wafer with its unique variation offsets."""

    wafer_id: str
    slot_number: int
    lot_id: str
    variation_seed: int
    parameter_offsets: dict[str, float] = field(default_factory=dict)
    quality: WaferQuality = WaferQuality.GOOD
    excursion_type: str | None = None


@dataclass
class Lot:
    """A lot of wafers with systematic and random variation."""

    lot_id: str
    wafers: list[Wafer]
    chamber_hours: float = 0.0

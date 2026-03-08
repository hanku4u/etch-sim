"""Finite state machine for process phase transitions."""

from __future__ import annotations

from ..models.recipe import ProcessPhase, Recipe, RecipeStep


class PhaseMachine:
    """Manages transitions through process phases based on elapsed time.

    The etch process is a strictly linear sequence of 7 phases with
    no branching. A simple index-based traversal is sufficient.
    """

    def __init__(self, recipe: Recipe) -> None:
        self._recipe = recipe
        self._step_index: int = 0
        self._phase_start_time: float = 0.0
        self._process_start_time: float = 0.0
        self._duration_adjustments: dict[int, float] = {}

    @property
    def current_step(self) -> RecipeStep:
        return self._recipe.steps[self._step_index]

    @property
    def current_phase(self) -> ProcessPhase:
        return self.current_step.phase

    @property
    def is_complete(self) -> bool:
        return self._step_index >= len(self._recipe.steps)

    def phase_elapsed(self, sim_time: float) -> float:
        """Seconds elapsed within the current phase."""
        return sim_time - self._phase_start_time

    def phase_progress(self, sim_time: float) -> float:
        """Fractional progress [0, 1] through current phase."""
        duration = self._effective_duration()
        elapsed = self.phase_elapsed(sim_time)
        return min(elapsed / duration, 1.0) if duration > 0 else 1.0

    def update(self, sim_time: float) -> bool:
        """Check if phase transition is needed. Returns True if phase changed."""
        if self.is_complete:
            return False
        duration = self._effective_duration()
        if self.phase_elapsed(sim_time) >= duration:
            self._step_index += 1
            self._phase_start_time = sim_time
            return True
        return False

    def start(self, sim_time: float) -> None:
        """Initialize for a new wafer process."""
        self._step_index = 0
        self._process_start_time = sim_time
        self._phase_start_time = sim_time

    def set_duration_adjustments(self, adjustments: dict[int, float]) -> None:
        """Set wafer-specific duration adjustments."""
        self._duration_adjustments = adjustments

    def _effective_duration(self) -> float:
        """Duration with wafer-specific adjustment applied."""
        step = self.current_step
        adj = self._duration_adjustments.get(self._step_index, 0.0)
        return step.duration_s + adj

"""Simulation clock supporting real-time and accelerated modes."""

from __future__ import annotations

import asyncio
import time


class SimulationClock:
    """Manages simulation time, supporting real-time and accelerated modes.

    Tracks wall-clock time to prevent drift accumulation. If processing
    a tick takes too long, it catches up by reducing the next sleep.
    """

    def __init__(
        self,
        tick_rate_hz: float = 10.0,
        time_scale: float = 1.0,
    ) -> None:
        self._tick_rate_hz = tick_rate_hz
        self._time_scale = time_scale
        self._start_time: float = 0.0
        self._elapsed: float = 0.0
        self._tick_count: int = 0

    @property
    def dt(self) -> float:
        """Time increment per tick in simulation seconds."""
        return (1.0 / self._tick_rate_hz) * self._time_scale

    @property
    def elapsed(self) -> float:
        return self._elapsed

    def start(self) -> None:
        self._start_time = time.monotonic()
        self._elapsed = 0.0
        self._tick_count = 0

    async def wait_next_tick(self) -> float:
        """Sleep until next tick, return new elapsed simulation time."""
        self._tick_count += 1
        self._elapsed += self.dt
        target_wall_time = self._start_time + (self._tick_count / self._tick_rate_hz)
        sleep_duration = target_wall_time - time.monotonic()
        if sleep_duration > 0:
            await asyncio.sleep(sleep_duration)
        return self._elapsed

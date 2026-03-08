"""Top-level simulator orchestrator: continuous, multi-tool operation."""

from __future__ import annotations

import asyncio
import signal
import sys
from ..excursions.excursion_manager import ExcursionManager
from ..models.recipe import Recipe
from ..output.base import OutputSink
from ..variation.wafer_variation import WaferVariationEngine
from .tool_runner import ToolRunner


class Simulator:
    """Runs the simulation continuously across multiple tools.

    Generates lots, distributes wafers across tool runners,
    and manages graceful shutdown on SIGINT.
    """

    def __init__(
        self,
        recipe: Recipe,
        outputs: list[OutputSink],
        num_tools: int = 1,
        wafers_per_lot: int = 25,
        tick_rate_hz: float = 10.0,
        time_scale: float = 1.0,
        excursion_rate: float = 0.08,
        lot_prefix: str = "LOT",
        rng_seed: int = 42,
        max_lots: int | None = None,
    ) -> None:
        self._recipe = recipe
        self._outputs = outputs
        self._wafers_per_lot = wafers_per_lot
        self._excursion_rate = excursion_rate
        self._lot_prefix = lot_prefix
        self._rng_seed = rng_seed
        self._max_lots = max_lots  # None = run forever
        self._shutdown = asyncio.Event()

        self._variation = WaferVariationEngine()
        self._excursion_mgr = ExcursionManager(
            excursion_rate=excursion_rate, rng_seed=rng_seed + 2000
        )

        # Create tool runners
        self._tools: list[ToolRunner] = []
        for i in range(num_tools):
            tool_id = f"TOOL-{i + 1:02d}"
            runner = ToolRunner(
                tool_id=tool_id,
                recipe=recipe,
                outputs=outputs,
                tick_rate_hz=tick_rate_hz,
                time_scale=time_scale,
                rng_seed=rng_seed + i * 100,
            )
            self._tools.append(runner)

    async def run(self) -> None:
        """Run the simulation continuously until shutdown."""
        # Set up signal handler for graceful shutdown
        loop = asyncio.get_running_loop()
        if sys.platform != "win32":
            loop.add_signal_handler(signal.SIGINT, self._handle_sigint)
            loop.add_signal_handler(signal.SIGTERM, self._handle_sigint)
        else:
            # On Windows, signal handlers in asyncio are limited
            signal.signal(signal.SIGINT, lambda *_: self._handle_sigint())

        for output in self._outputs:
            await output.initialize()

        try:
            lot_number = 0
            while not self._shutdown.is_set():
                lot_number += 1

                # Stop after max_lots if set (non-continuous mode)
                if self._max_lots is not None and lot_number > self._max_lots:
                    break

                lot_id = f"{self._lot_prefix}{lot_number:03d}"

                lot = self._variation.generate_lot(
                    lot_id=lot_id,
                    num_wafers=self._wafers_per_lot,
                    base_seed=self._rng_seed + lot_number * 10000,
                )

                # Assign excursions to wafers
                excursions = {}
                for wafer in lot.wafers:
                    exc = self._excursion_mgr.assign_excursion(wafer)
                    if exc is not None:
                        excursions[wafer.wafer_id] = exc

                # Distribute wafers across tools using a shared queue
                wafer_queue: asyncio.Queue = asyncio.Queue()
                for wafer in lot.wafers:
                    await wafer_queue.put(wafer)

                # Run all tools concurrently, each pulling from queue
                tasks = []
                for tool in self._tools:
                    task = asyncio.create_task(
                        self._tool_worker(tool, wafer_queue, excursions)
                    )
                    tasks.append(task)

                await asyncio.gather(*tasks)

                if self._shutdown.is_set():
                    break

        finally:
            for output in self._outputs:
                await output.finalize()

    async def _tool_worker(
        self,
        tool: ToolRunner,
        wafer_queue: asyncio.Queue,
        excursions: dict,
    ) -> None:
        """Worker loop for one tool: pull wafers from queue and process them."""
        while not wafer_queue.empty():
            if self._shutdown.is_set():
                return

            try:
                wafer = wafer_queue.get_nowait()
            except asyncio.QueueEmpty:
                return

            excursion = excursions.get(wafer.wafer_id)
            await tool.process_wafer(wafer, excursion)

    def _handle_sigint(self) -> None:
        """Handle SIGINT for graceful shutdown."""
        if self._shutdown.is_set():
            # Second SIGINT: force exit
            sys.exit(1)

        print("\n[Shutting down gracefully... press Ctrl+C again to force]")
        self._shutdown.set()
        for tool in self._tools:
            tool.request_shutdown()

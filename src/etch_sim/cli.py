"""CLI entry point for the etch process simulator."""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="etch-sim",
        description="Semiconductor Etch Process Data Simulator",
    )
    parser.add_argument(
        "recipe",
        type=Path,
        help="Path to YAML recipe file",
    )
    parser.add_argument(
        "-o",
        "--output-dir",
        type=Path,
        default=Path("./output"),
        help="Output directory for data files (default: ./output)",
    )
    parser.add_argument(
        "--format",
        choices=["parquet", "console", "both"],
        default="parquet",
        help="Output format (default: parquet)",
    )
    parser.add_argument(
        "--tools",
        type=int,
        default=1,
        help="Number of etch chambers to simulate concurrently (default: 1)",
    )
    parser.add_argument(
        "--tick-rate",
        type=float,
        default=10.0,
        help="Samples per second (default: 10 Hz)",
    )
    parser.add_argument(
        "--time-scale",
        type=float,
        default=1.0,
        help="Time acceleration factor (default: 1.0 = real-time)",
    )
    parser.add_argument(
        "--wafers",
        type=int,
        default=25,
        help="Number of wafers per lot (default: 25)",
    )
    parser.add_argument(
        "--lot-id",
        type=str,
        default="LOT",
        help="Lot ID prefix (default: LOT, auto-increments: LOT001, LOT002, ...)",
    )
    parser.add_argument(
        "--excursion-rate",
        type=float,
        default=0.08,
        help="Fraction of wafers with anomalies (default: 0.08)",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Random seed for reproducibility (default: 42)",
    )

    # Run-duration controls (mutually informative, not exclusive)
    parser.add_argument(
        "--continuous",
        action="store_true",
        default=False,
        help="Run indefinitely until Ctrl+C (overrides --lots)",
    )
    parser.add_argument(
        "--lots",
        type=int,
        default=1,
        help="Number of lots to process before exiting (default: 1, ignored with --continuous)",
    )
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    asyncio.run(run_simulation(args))


async def run_simulation(args: argparse.Namespace) -> None:
    """Wire everything together and run."""
    from .config.recipe_loader import load_recipe
    from .engine.simulator import Simulator
    from .output.base import OutputSink

    recipe = load_recipe(args.recipe)

    outputs: list[OutputSink] = []

    if args.format in ("parquet", "both"):
        from .output.parquet_output import ParquetOutputSink

        outputs.append(ParquetOutputSink(output_dir=args.output_dir))

    if args.format in ("console", "both"):
        from .output.console_output import ConsoleOutputSink

        outputs.append(ConsoleOutputSink())

    if not outputs:
        from .output.parquet_output import ParquetOutputSink

        outputs.append(ParquetOutputSink(output_dir=args.output_dir))

    max_lots = None if args.continuous else args.lots

    simulator = Simulator(
        recipe=recipe,
        outputs=outputs,
        num_tools=args.tools,
        wafers_per_lot=args.wafers,
        tick_rate_hz=args.tick_rate,
        time_scale=args.time_scale,
        excursion_rate=args.excursion_rate,
        lot_prefix=args.lot_id,
        rng_seed=args.seed,
        max_lots=max_lots,
    )

    run_mode = "continuous (Ctrl+C to stop)" if args.continuous else f"{args.lots} lot(s)"
    print(f"Starting etch simulator:")
    print(f"  Recipe: {recipe.name}")
    print(f"  Tools: {args.tools}")
    print(f"  Tick rate: {args.tick_rate} Hz")
    print(f"  Time scale: {args.time_scale}x")
    print(f"  Wafers/lot: {args.wafers}")
    print(f"  Mode: {run_mode}")
    print(f"  Excursion rate: {args.excursion_rate:.0%}")
    print(f"  Output: {args.format} -> {args.output_dir}")
    if args.continuous:
        print(f"  Press Ctrl+C to stop\n")
    else:
        print()

    await simulator.run()

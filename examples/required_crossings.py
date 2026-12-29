"""Query all six levels with fresh solvers. Run after `maturin develop --release`."""

import argparse
from statistics import median
from time import perf_counter_ns

import lle
from lle.solver import Crossing


def benchmark(crossing: Crossing, t_max: int, repeats: int):
    """Report median call times, excluding map construction and import time."""
    if repeats < 1:
        raise ValueError("repeats must be positive")
    print(f"{crossing}, t_max={t_max}, median of {repeats} fresh queries")
    print("level  all gems  time (ms)  minimum team counts by laser ID")
    for level in range(1, 7):
        world = lle.World.level(level)
        for gems in (False, True):
            times = []
            result = None
            for _ in range(repeats):
                start = perf_counter_ns()
                result = lle.required_crossings(world, t_max, crossing=crossing, collect_gems=gems)
                times.append((perf_counter_ns() - start) / 1e6)
            counts = "no win" if result is None else str(result.minimum_crossings)
            print(f"{level:5}  {gems!s:8}  {median(times):9.2f}  {counts}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--crossing", choices=("entry", "traversal", "cooperative"), default="traversal")
    parser.add_argument("--t-max", type=int, default=30)
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    benchmark(args.crossing, args.t_max, args.repeats)

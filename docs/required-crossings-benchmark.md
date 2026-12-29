# Required laser crossings on the built-in levels

These measurements use a **30-step horizon** so that both objectives have a winning plan on every level. The exits objective allows agents to skip gems. The gems objective requires them to collect every gem and exit. See the [API and shaping guide](required-crossings.md) for precise event definitions.

## Query time

Each cell gives the median time in milliseconds of three calls to `lle.required_crossings` with a fresh solver. Times include SAT encoding, feasibility, all individual and team minima, and returning the result to Python. They exclude imports and world construction. The final row sums the six medians. A reused `Solver` caches identical queries.

| Level | Entry, exits | Entry, gems | Traversal, exits | Traversal, gems | Cooperative, exits | Cooperative, gems |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 7,80 | 9,85 | 8,05 | 10,02 | 8,19 | 10,69 |
| 2 | 18,82 | 23,74 | 19,05 | 24,67 | 19,18 | 24,73 |
| 3 | 30,62 | 29,17 | 33,17 | 32,75 | 26,54 | 30,84 |
| 4 | 28,48 | 26,95 | 25,71 | 27,84 | 27,51 | 27,79 |
| 5 | 76,86 | 1 328,44 | 71,88 | 1 085,85 | 43,25 | 295,29 |
| 6 | 85,36 | 281,70 | 104,32 | 84,30 | 67,08 | 96,64 |
| **Total** | 247,94 | 1 699,85 | 262,18 | 1 265,43 | 191,75 | 485,98 |

Level 5 with all gems took the longest for each event definition. Timings depend on the machine, horizon and SAT search. The team minima below are exact for the selected horizon and solver model.

## Minimum team counts

Each cell lists the counts in ascending laser ID order, starting at zero. Levels 1 and 2 have no lasers. A zero means the corresponding source can be avoided.

| Level | Entry, exits | Entry, gems | Traversal, exits | Traversal, gems | Cooperative, exits | Cooperative, gems |
| --- | --- | --- | --- | --- | --- | --- |
| 3 | 2 | 2 | 2 | 2 | 1 | 1 |
| 4 | 2, 2 | 2, 2 | 2, 2 | 2, 2 | 1, 1 | 1, 1 |
| 5 | 0, 4 | 3, 5 | 0, 4 | 2, 4 | 0, 3 | 0, 3 |
| 6 | 0, 4, 4 | 2, 4, 5 | 0, 4, 4 | 2, 4, 4 | 0, 3, 3 | 0, 3, 3 |

Level 6 illustrates the distinction between visits and traversals. Reaching the gem in the right-hand pocket requires an additional entry into source 2. That visit can end on the same side, so the minimum number of complete traversals stays at four. For the upper-left gem, agent 2 must cross source 0 twice. Agent 2 owns that beam, so these crossings require no assistance.

## Reproducing the timings

The measurements used CPython 3.14.6 on Linux x86-64 with an Intel Xeon E5-2640 v4 and an optimized Rust build. From the repository root with the development environment activated, run

```bash
maturin develop --release
for mode in entry traversal cooperative; do
    timeout 60 python examples/required_crossings.py --crossing "$mode" --t-max 30 --repeats 3
    [ $? -eq 124 ] && echo "=== Timeout reached ! ==="
done
```

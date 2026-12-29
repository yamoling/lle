from typing import Literal

SolveModeLiteral = Literal[
    "standard",
    "no-cooperation",
    "no-asymmetric",
    "no-mutual",
    "no-fully-coupled",
    "no-sequence",
    "no-convergence",
    "no-divergence",
    "no-interdependence",
]

Crossing = Literal["entry", "traversal", "cooperative"]

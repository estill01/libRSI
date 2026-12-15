"""Host-selected numerical proposals with no dependency on an array library."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

type Vector = tuple[float, ...]
type Design = tuple[Vector, ...]


@dataclass(frozen=True, slots=True)
class LinearSolver:
    """A versioned development fitter, supplied by the host as trusted local code.

    The first column is the constant one. Return one finite Python coefficient
    per column in the same order. The host retains the input rows, model
    construction, validation and all decisions about the resulting proposal.
    """

    identity: str
    solve: Callable[[Design, Vector], Vector]

    def __post_init__(self) -> None:
        if (
            type(self.identity) is not str
            or not self.identity.strip()
            or self.identity != self.identity.strip()
        ):
            raise ValueError("supply a versioned solver identity without surrounding whitespace")
        if not callable(self.solve):
            raise TypeError("expected a callable linear solver")

    def coefficients(self, design: Design, targets: Vector) -> Vector:
        if (
            not design
            or len(design) != len(targets)
            or any(len(row) != len(design[0]) or not row or row[0] != 1 for row in design)
        ):
            raise ValueError("expected aligned rows with a leading constant column")
        result = self.solve(design, targets)
        if type(result) is not tuple or len(result) != len(design[0]):
            raise ValueError("return a tuple with one coefficient per column")
        try:
            if all(type(v) in (int, float) and math.isfinite(v) for v in result):
                return tuple(map(float, result))
        except OverflowError:
            pass
        raise ValueError("return finite non-boolean coefficients")

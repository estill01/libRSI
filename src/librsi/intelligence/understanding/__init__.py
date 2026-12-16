"""Local, advisory checks over optional computational representations."""

from ._design import Contrast, contrasts, structure
from ._findings import capture, measurement_screen
from ._review import Conclusion, Projection, Understanding, review

__all__ = [
    "Conclusion",
    "Contrast",
    "Projection",
    "Understanding",
    "capture",
    "contrasts",
    "measurement_screen",
    "review",
    "structure",
]

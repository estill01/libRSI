"""Restricted real arithmetic, solver evidence and polynomial development search."""

from .algebra import Expression
from .discovery import PolynomialFit, SymbolicRegression, fit_polynomial
from .verification import Certificate, verify

__all__ = [
    "Certificate",
    "Expression",
    "PolynomialFit",
    "SymbolicRegression",
    "fit_polynomial",
    "verify",
]

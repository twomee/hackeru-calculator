"""Errors the calculator raises for problems the user can fix.

The CLI catches ``CalculatorError`` (and only that) to print a friendly message.
Any other exception is a bug and is allowed to surface.
"""


class CalculatorError(Exception):
    """Base class for all user-facing calculator errors."""


class ParseError(CalculatorError):
    """The input line is not a valid ``<number> <op> <number>`` expression."""


class DivisionByZeroError(CalculatorError):
    """The right-hand operand of a division is zero."""


class InvalidOperandError(CalculatorError):
    """An operand is not a finite number (NaN or Infinity)."""


class ResultOutOfRangeError(CalculatorError):
    """The result is too large or too small (non-zero) for the calculator's exponent range."""

"""Pure arithmetic on ``Decimal`` values. No text parsing, no I/O.

Precision policy:

* ``+``, ``-`` and ``*`` are **exact**: they run with the maximum precision ``decimal``
  supports, so every digit of the result is correct, however long it is.
* ``/`` is rounded to ``DIVISION_PRECISION`` significant digits, because results like
  ``1 / 3`` have no finite decimal representation.

Every operation runs in a fresh context from ``decimal_context()``. Every field of that
context is pinned explicitly, so results never depend on Python's global decimal state
(neither the thread's current context nor ``decimal.DefaultContext``), and calls never
share mutable state (context flags) with each other or with other threads.

The only exceptions this module raises for ``Decimal`` input are ``CalculatorError``
subclasses.
"""

from collections.abc import Callable
from decimal import (
    MAX_PREC,
    ROUND_HALF_EVEN,
    Context,
    Decimal,
    DivisionByZero,
    InvalidOperation,
    Overflow,
    Underflow,
)
from enum import Enum

from calculator.errors import DivisionByZeroError, InvalidOperandError, ResultOutOfRangeError

DIVISION_PRECISION = 28

# Python's own default exponent limits, pinned so changes to DefaultContext can't leak in.
_EMAX = 999_999
_EMIN = -999_999


class Operator(Enum):
    """The four supported operations, keyed by their symbol."""

    ADD = "+"
    SUBTRACT = "-"
    MULTIPLY = "*"
    DIVIDE = "/"


def decimal_context(precision: int = MAX_PREC) -> Context:
    """Return a new, fully specified context. The default precision means "exact"."""
    return Context(
        prec=precision,
        rounding=ROUND_HALF_EVEN,
        Emax=_EMAX,
        Emin=_EMIN,
        capitals=1,
        clamp=0,
        flags=[],
        traps=[InvalidOperation, DivisionByZero, Overflow, Underflow],
    )


def require_finite(*values: Decimal, message: str = "operands must be finite numbers") -> None:
    """Raise ``InvalidOperandError`` unless every value is finite (not NaN or Infinity)."""
    if not all(value.is_finite() for value in values):
        raise InvalidOperandError(message)


def run_in_range(operation: Callable[[], Decimal]) -> Decimal:
    """Run a decimal computation, turning exponent overflow/underflow into a CalculatorError."""
    try:
        return operation()
    except Overflow as error:
        raise ResultOutOfRangeError("result is too large") from error
    except Underflow as error:
        raise ResultOutOfRangeError("result is too small") from error


def _apply(
    operation: Callable[[Context, Decimal, Decimal], Decimal],
    left: Decimal,
    right: Decimal,
    *,
    precision: int = MAX_PREC,
    reject_zero_divisor: bool = False,
) -> Decimal:
    require_finite(left, right)  # first, so NaN / 0 reports the bad operand
    if reject_zero_divisor and right == 0:
        raise DivisionByZeroError("division by zero")
    return run_in_range(lambda: operation(decimal_context(precision), left, right))


def add(left: Decimal, right: Decimal) -> Decimal:
    """Return ``left + right`` exactly."""
    return _apply(Context.add, left, right)


def subtract(left: Decimal, right: Decimal) -> Decimal:
    """Return ``left - right`` exactly."""
    return _apply(Context.subtract, left, right)


def multiply(left: Decimal, right: Decimal) -> Decimal:
    """Return ``left * right`` exactly."""
    return _apply(Context.multiply, left, right)


def divide(left: Decimal, right: Decimal) -> Decimal:
    """Return ``left / right``, rounded to ``DIVISION_PRECISION`` significant digits.

    Raises ``DivisionByZeroError`` when ``right`` is zero (including ``-0``).
    """
    return _apply(
        Context.divide,
        left,
        right,
        precision=DIVISION_PRECISION,
        reject_zero_divisor=True,
    )


_OPERATIONS: dict[Operator, Callable[[Decimal, Decimal], Decimal]] = {
    Operator.ADD: add,
    Operator.SUBTRACT: subtract,
    Operator.MULTIPLY: multiply,
    Operator.DIVIDE: divide,
}


def calculate(operator: Operator, left: Decimal, right: Decimal) -> Decimal:
    """Apply ``operator`` to the two operands.

    Raises only ``CalculatorError`` subclasses for any ``Decimal`` input.
    """
    return _OPERATIONS[operator](left, right)

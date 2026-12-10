"""Pure arithmetic on ``Decimal`` values. No text parsing, no I/O.

Every operation runs in a fresh decimal context from ``decimal_context()``. Every field
of that context is pinned explicitly, so results never depend on Python's global decimal
state (neither the thread's current context nor ``decimal.DefaultContext``), and calls
never share mutable state (context flags) with each other or with other threads.

The only exceptions this module raises are ``CalculatorError`` subclasses.
"""

from collections.abc import Callable
from decimal import (
    ROUND_HALF_EVEN,
    Context,
    Decimal,
    DivisionByZero,
    InvalidOperation,
    Overflow,
)
from enum import Enum

from calculator.errors import DivisionByZeroError, InvalidOperandError, ResultTooLargeError

PRECISION = 28


class Operator(Enum):
    """The four supported operations, keyed by their symbol."""

    ADD = "+"
    SUBTRACT = "-"
    MULTIPLY = "*"
    DIVIDE = "/"


# Python's own defaults are Emax=999999 / Emin=-999999; pinned here so that changes to
# decimal.DefaultContext can't leak in.
_EMAX = 999_999
_EMIN = -999_999


def decimal_context() -> Context:
    """Return a new, fully specified context for one calculation."""
    return Context(
        prec=PRECISION,
        rounding=ROUND_HALF_EVEN,
        Emax=_EMAX,
        Emin=_EMIN,
        capitals=1,
        clamp=0,
        flags=[],
        traps=[InvalidOperation, DivisionByZero, Overflow],
    )


def require_finite(*values: Decimal, message: str = "operands must be finite numbers") -> None:
    """Raise ``InvalidOperandError`` unless every value is finite (not NaN or Infinity)."""
    if not all(value.is_finite() for value in values):
        raise InvalidOperandError(message)


def _apply(
    operation: Callable[[Context, Decimal, Decimal], Decimal], left: Decimal, right: Decimal
) -> Decimal:
    require_finite(left, right)
    try:
        return operation(decimal_context(), left, right)
    except Overflow as error:
        raise ResultTooLargeError("result is too large") from error


def add(left: Decimal, right: Decimal) -> Decimal:
    """Return ``left + right``."""
    return _apply(Context.add, left, right)


def subtract(left: Decimal, right: Decimal) -> Decimal:
    """Return ``left - right``."""
    return _apply(Context.subtract, left, right)


def multiply(left: Decimal, right: Decimal) -> Decimal:
    """Return ``left * right``."""
    return _apply(Context.multiply, left, right)


def divide(left: Decimal, right: Decimal) -> Decimal:
    """Return ``left / right``, rounded to ``PRECISION`` significant digits.

    Raises ``DivisionByZeroError`` when ``right`` is zero (including ``-0``).
    """
    require_finite(left, right)  # before the zero check, so NaN / 0 reports the bad operand
    if right == 0:
        raise DivisionByZeroError("division by zero")
    return _apply(Context.divide, left, right)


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

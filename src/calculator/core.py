"""Pure arithmetic on ``Decimal`` values. No text parsing, no I/O.

Every operation runs in a fresh decimal context from ``decimal_context()``, so results
never depend on Python's global decimal context, and calls never share mutable state
(context flags) with each other or with other threads.

The only exceptions this module raises are ``CalculatorError`` subclasses.
"""

from collections.abc import Callable
from decimal import ROUND_HALF_EVEN, Context, Decimal, Overflow
from enum import Enum

from calculator.errors import DivisionByZeroError, InvalidOperandError, ResultTooLargeError

PRECISION = 28


class Operator(Enum):
    """The four supported operations, keyed by their symbol."""

    ADD = "+"
    SUBTRACT = "-"
    MULTIPLY = "*"
    DIVIDE = "/"


def decimal_context() -> Context:
    """Return a new context with the calculator's precision and rounding."""
    return Context(prec=PRECISION, rounding=ROUND_HALF_EVEN)


def _apply(
    operation: Callable[[Context, Decimal, Decimal], Decimal], left: Decimal, right: Decimal
) -> Decimal:
    if not (left.is_finite() and right.is_finite()):
        raise InvalidOperandError("operands must be finite numbers")
    try:
        return operation(decimal_context(), left, right)
    except Overflow as error:
        raise ResultTooLargeError("result is too large") from error


def add(left: Decimal, right: Decimal) -> Decimal:
    return _apply(Context.add, left, right)


def subtract(left: Decimal, right: Decimal) -> Decimal:
    return _apply(Context.subtract, left, right)


def multiply(left: Decimal, right: Decimal) -> Decimal:
    return _apply(Context.multiply, left, right)


def divide(left: Decimal, right: Decimal) -> Decimal:
    if right.is_finite() and right == 0:
        raise DivisionByZeroError("division by zero")
    return _apply(Context.divide, left, right)


_OPERATIONS: dict[Operator, Callable[[Decimal, Decimal], Decimal]] = {
    Operator.ADD: add,
    Operator.SUBTRACT: subtract,
    Operator.MULTIPLY: multiply,
    Operator.DIVIDE: divide,
}


def calculate(operator: Operator, left: Decimal, right: Decimal) -> Decimal:
    """Apply ``operator`` to the two operands."""
    return _OPERATIONS[operator](left, right)

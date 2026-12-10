"""Pure arithmetic on ``Decimal`` values. No text parsing, no I/O.

All operations go through a private decimal context, so results never depend on
whatever the caller (or another library) did to Python's global decimal context.
"""

from collections.abc import Callable
from decimal import Context, Decimal
from enum import Enum

from calculator.errors import DivisionByZeroError

PRECISION = 28
_CONTEXT = Context(prec=PRECISION)


class Operator(Enum):
    """The four supported operations, keyed by their symbol."""

    ADD = "+"
    SUBTRACT = "-"
    MULTIPLY = "*"
    DIVIDE = "/"


def add(left: Decimal, right: Decimal) -> Decimal:
    return _CONTEXT.add(left, right)


def subtract(left: Decimal, right: Decimal) -> Decimal:
    return _CONTEXT.subtract(left, right)


def multiply(left: Decimal, right: Decimal) -> Decimal:
    return _CONTEXT.multiply(left, right)


def divide(left: Decimal, right: Decimal) -> Decimal:
    if right == 0:
        raise DivisionByZeroError("division by zero")
    return _CONTEXT.divide(left, right)


_OPERATIONS: dict[Operator, Callable[[Decimal, Decimal], Decimal]] = {
    Operator.ADD: add,
    Operator.SUBTRACT: subtract,
    Operator.MULTIPLY: multiply,
    Operator.DIVIDE: divide,
}


def calculate(operator: Operator, left: Decimal, right: Decimal) -> Decimal:
    """Apply ``operator`` to the two operands."""
    return _OPERATIONS[operator](left, right)

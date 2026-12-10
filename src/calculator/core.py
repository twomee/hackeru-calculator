"""Pure arithmetic on ``Decimal`` values. No text parsing, no I/O.

Precision policy:

* ``+``, ``-`` and ``*`` are **exact**: every digit of the result is correct, however
  long it is.
* ``/`` is exact whenever the quotient has a finite decimal form (``1 / 8`` → ``0.125``,
  ``123456789012345678901234567891 / 2`` → ``...945.5``). Quotients that repeat forever
  (``1 / 3``) are rounded to ``DIVISION_PRECISION`` significant digits.

Operands and results must lie within the range ``1E-999999`` to ``1E+999999`` (see
``_decimal``). Every operation runs in a fresh, fully pinned decimal context, so results
never depend on Python's global decimal state and calls never share mutable state.

The only exceptions this module raises for ``Decimal`` input are ``CalculatorError``
subclasses.
"""

from collections.abc import Callable
from decimal import Context, Decimal, Inexact
from enum import Enum

from calculator._decimal import decimal_context, require_valid_operands, run_in_range
from calculator.errors import DivisionByZeroError

DIVISION_PRECISION = 28


class Operator(Enum):
    """The four supported operations, keyed by their symbol."""

    ADD = "+"
    SUBTRACT = "-"
    MULTIPLY = "*"
    DIVIDE = "/"


def _exact(
    operation: Callable[[Context, Decimal, Decimal], Decimal], left: Decimal, right: Decimal
) -> Decimal:
    require_valid_operands(left, right)
    return run_in_range(lambda: operation(decimal_context(), left, right))


def add(left: Decimal, right: Decimal) -> Decimal:
    """Return ``left + right`` exactly."""
    return _exact(Context.add, left, right)


def subtract(left: Decimal, right: Decimal) -> Decimal:
    """Return ``left - right`` exactly."""
    return _exact(Context.subtract, left, right)


def multiply(left: Decimal, right: Decimal) -> Decimal:
    """Return ``left * right`` exactly."""
    return _exact(Context.multiply, left, right)


def _significant_digits(value: Decimal) -> int:
    return len(value.as_tuple().digits)


def _quotient(left: Decimal, right: Decimal) -> Decimal:
    # If left / right terminates, its significant digits number at most
    # digits(left) + log2(right), and log2(right) < 4 * digits(right). Dividing at that
    # precision is therefore exact exactly when the quotient terminates; the Inexact flag
    # tells us which case we're in. (Dividing at MAX_PREC instead would try to build a
    # near-infinite expansion for 1 / 3.)
    bound = _significant_digits(left) + 4 * _significant_digits(right) + 2
    context = decimal_context(max(bound, DIVISION_PRECISION))
    quotient = context.divide(left, right)
    if not context.flags[Inexact]:
        return quotient
    # Repeating decimal: divide again at the target precision, so the result is rounded
    # once (rounding the long quotient down to 28 digits could round twice).
    return decimal_context(DIVISION_PRECISION).divide(left, right)


def divide(left: Decimal, right: Decimal) -> Decimal:
    """Return ``left / right``: exact if the quotient terminates, else 28 significant digits.

    Raises ``DivisionByZeroError`` when ``right`` is zero (including ``-0``).
    """
    require_valid_operands(left, right)  # first, so NaN / 0 reports the bad operand
    if right == 0:
        raise DivisionByZeroError("division by zero")
    return run_in_range(lambda: _quotient(left, right))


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

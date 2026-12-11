"""Pure arithmetic on ``Decimal`` values. No text parsing, no I/O.

Precision policy:

* ``+``, ``-`` and ``*`` are **exact**: every digit of the result is correct, however
  long it is.
* ``/`` is exact whenever the quotient has a finite decimal form (``1 / 8`` → ``0.125``,
  ``123456789012345678901234567891 / 2`` → ``...945.5``). Quotients that repeat forever
  (``1 / 3``) are rounded: below 1 to ``DIVISION_PRECISION`` significant digits, and
  from 1 up to ``DIVISION_PRECISION`` decimal places, keeping every integer digit.

Operands and results must lie within the range ``1E-999999`` to ``1E+999999`` (see
``_decimal``). Every operation runs in a fresh, fully pinned decimal context, so results
never depend on Python's global decimal state and calls never share mutable state.

The only exceptions this module raises for ``Decimal`` input are ``CalculatorError``
subclasses.
"""

from collections.abc import Callable
from decimal import ROUND_DOWN, Context, Decimal, Inexact, Overflow
from enum import Enum

from calculator._decimal import (
    TOO_SMALL,
    decimal_context,
    fit_to_range,
    guard_range,
    range_rounding_context,
    valid_operands,
)
from calculator.errors import DivisionByZeroError, ResultOutOfRangeError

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
    left, right = valid_operands(left, right)
    return guard_range(lambda: fit_to_range(operation(decimal_context(), left, right)))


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
    # Fast path: most quotients (6 / 3, 1 / 8, 1 / 3 ...) are settled at 28 digits. The
    # range-rounding context also drops digits below 1E-999999 in the same single rounding.
    rounding = range_rounding_context(DIVISION_PRECISION)
    rounded: Decimal | None
    try:
        rounded = rounding.divide(left, right)
    except Overflow:
        # Rounding to 28 digits went past 1E+999999, but a longer exact quotient may
        # still be in range ("9" * 30 + "E+999970" / 1): let the exact path decide.
        rounded = None
    else:
        if not rounding.flags[Inexact]:
            return rounded  # exact, and within range

    # Is the quotient a longer terminating decimal? If left / right terminates, it has at
    # most digits(left) + log2(right) significant digits, and log2(right) < 4 * digits(right).
    # At that precision the division is exact exactly when the quotient terminates.
    bound = _significant_digits(left) + 4 * _significant_digits(right) + 2
    exact = decimal_context(bound)
    quotient = exact.divide(left, right)
    if not exact.flags[Inexact]:
        # Terminating. Like + - *, digits below the range are rounded off once.
        return fit_to_range(quotient)

    # Repeating, from 1 up: every integer digit, plus 28 decimals. Rounding inside the
    # integer part would print a wrong whole number (1000000000000000000000000000001 / 3
    # → "…333300"). These digits sit far above the range's last digit, so a plain context
    # rounds once (and still traps Overflow for a quotient that is really too large).
    integer_digits = _integer_digits(left, right)
    if integer_digits:
        return decimal_context(integer_digits + DIVISION_PRECISION).divide(left, right)

    # Repeating, below 1: the 28-digit value, rounded once (also to the range's last digit).
    assert rounded is not None  # only a quotient above 1E+999970 can overflow at 28 digits
    if not rounded:
        raise ResultOutOfRangeError(TOO_SMALL)
    return rounded


def _integer_digits(left: Decimal, right: Decimal) -> int:
    """Digits before the decimal point of ``|left / right|`` (0 when it is below 1)."""
    # Truncating, unlike rounding, can't carry 9.99… up to 10 and miscount the digits.
    truncating = decimal_context(DIVISION_PRECISION)
    truncating.rounding = ROUND_DOWN
    return max(truncating.divide(left, right).adjusted() + 1, 0)


def divide(left: Decimal, right: Decimal) -> Decimal:
    """Return ``left / right``: exact if the quotient terminates, else rounded (see module).

    Raises ``DivisionByZeroError`` when ``right`` is zero (including ``-0``).
    """
    left, right = valid_operands(left, right)  # first, so NaN / 0 reports the bad operand
    if right == 0:
        raise DivisionByZeroError("division by zero")
    return guard_range(lambda: _quotient(left, right))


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

"""Decimal plumbing shared by ``core`` and ``formatting``. Private to the package.

The calculator's numeric range is the same as Python's default decimal range: every
non-zero value has its most significant digit at a power of ten between ``EMIN`` and
``EMAX``, and no digit below ``10**EMIN``. Values are checked against that range
*before* any exact arithmetic, so an operand like ``1E+999999999999`` can never make
an exact result need billions of digits.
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

from calculator.errors import InvalidOperandError, ResultOutOfRangeError

# Python's own default exponent limits, pinned so changes to DefaultContext can't leak in.
EMAX = 999_999
EMIN = -999_999


def decimal_context(precision: int = MAX_PREC) -> Context:
    """Return a new, fully specified context. The default precision means "exact"."""
    return Context(
        prec=precision,
        rounding=ROUND_HALF_EVEN,
        Emax=EMAX,
        Emin=EMIN,
        capitals=1,
        clamp=0,
        flags=[],
        traps=[InvalidOperation, DivisionByZero, Overflow, Underflow],
    )


def is_in_range(value: Decimal) -> bool:
    """True if every digit of ``value`` lies within the calculator's range.

    ``value`` must be finite; callers reject NaN and Infinity first.
    """
    lowest_digit = value.as_tuple().exponent
    assert isinstance(lowest_digit, int)  # always an int for finite values
    highest_digit = value.adjusted() if value else lowest_digit
    return lowest_digit >= EMIN and highest_digit <= EMAX


def require_valid_operands(*values: Decimal) -> None:
    """Raise ``InvalidOperandError`` for NaN, Infinity, or values outside the range."""
    if not all(value.is_finite() for value in values):
        raise InvalidOperandError("operands must be finite numbers")
    if not all(is_in_range(value) for value in values):
        raise InvalidOperandError(
            f"operands must be within the calculator's range (1E{EMIN} to 1E+{EMAX})"
        )


def check_result_range(value: Decimal) -> Decimal:
    """Return ``value`` unchanged, or raise ``ResultOutOfRangeError`` if it is out of range."""
    if value and value.adjusted() > EMAX:
        raise ResultOutOfRangeError("result is too large")
    if not is_in_range(value):
        raise ResultOutOfRangeError("result is too small")
    return value


def run_in_range(operation: Callable[[], Decimal]) -> Decimal:
    """Run a decimal computation; out-of-range results raise ``ResultOutOfRangeError``."""
    try:
        result = operation()
    except Overflow as error:
        raise ResultOutOfRangeError("result is too large") from error
    except Underflow as error:
        raise ResultOutOfRangeError("result is too small") from error
    return check_result_range(result)

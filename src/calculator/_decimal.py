"""Decimal plumbing shared by ``core`` and ``formatting``. Private to the package.

The calculator's range is ``1E-999999`` to ``1E+999999`` (Python's default exponent
limits): a non-zero value is in range when its highest digit is at most ``10**EMAX`` and
its lowest *significant* digit is at least ``10**EMIN``. Trailing zeros don't count, and
zero is always in range. Operands are checked and canonicalized (trailing zeros
stripped) *before* any exact arithmetic, so no operand can make an exact result need
billions of digits.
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
)

from calculator.errors import InvalidNumberError, ResultOutOfRangeError

# Python's own default exponent limits, pinned so changes to DefaultContext can't leak in.
EMAX = 999_999
EMIN = -999_999
_SMALLEST_DIGIT = Decimal(f"1E{EMIN}")

TOO_LARGE = "result is too large"
TOO_SMALL = "result is too small (closer to zero than 1E-999999)"


def _context(precision: int, emin: int) -> Context:
    # Underflow is not trapped: it only happens on inexact results, which callers detect
    # through the Inexact flag or a zero result. Overflow always means "too large".
    return Context(
        prec=precision,
        rounding=ROUND_HALF_EVEN,
        Emax=EMAX,
        Emin=emin,
        capitals=1,
        clamp=0,
        flags=[],
        traps=[InvalidOperation, DivisionByZero, Overflow],
    )


def decimal_context(precision: int = MAX_PREC) -> Context:
    """Return a new, fully specified context. The default precision means "exact"."""
    return _context(precision, EMIN)


def range_rounding_context(precision: int) -> Context:
    """Return a context that rounds to ``precision`` digits *and* to the range's last digit.

    Setting ``Emin`` to ``EMIN + precision - 1`` makes the smallest representable digit
    (``Etiny``) exactly ``10**EMIN``, so ``decimal`` drops digits below the range in the
    same single rounding step; callers treat a non-zero value that rounds to zero as
    "too small". Only meant for small precisions.
    """
    return _context(precision, EMIN + precision - 1)


def _lowest_significant_digit(value: Decimal) -> int:
    """Exponent of the last non-zero digit of a finite, non-zero ``value``."""
    _, digits, exponent = value.as_tuple()
    assert isinstance(exponent, int)  # always an int for finite values
    trailing_zeros = len(digits) - len("".join(map(str, digits)).rstrip("0"))
    return exponent + trailing_zeros


def is_in_range(value: Decimal) -> bool:
    """True if a finite ``value`` lies within the calculator's range."""
    if not value:
        return True
    return value.adjusted() <= EMAX and _lowest_significant_digit(value) >= EMIN


def _canonical(value: Decimal) -> Decimal:
    """``value`` without trailing zeros; any zero becomes plain ``0``."""
    if not value:
        return Decimal(0)  # drops any exponent, e.g. 0E-999999999999
    sign, digits, exponent = value.as_tuple()
    assert isinstance(exponent, int)
    lowest = _lowest_significant_digit(value)
    return Decimal((sign, digits[: len(digits) - (lowest - exponent)], lowest))


def valid_operands(left: Decimal, right: Decimal) -> tuple[Decimal, Decimal]:
    """Validate both operands and return them canonicalized.

    Raises ``InvalidNumberError`` for NaN, Infinity, or values outside the range.
    """
    if not (left.is_finite() and right.is_finite()):
        raise InvalidNumberError("operands must be finite numbers")
    if not (is_in_range(left) and is_in_range(right)):
        raise InvalidNumberError(
            f"operands must be within the calculator's range (1E{EMIN} to 1E+{EMAX})"
        )
    return _canonical(left), _canonical(right)


def fit_to_range(value: Decimal) -> Decimal:
    """Round an exact result (once) to the range's last digit if it has digits below it.

    Values above the range never get here: the exact contexts trap Overflow first.
    Raises ``ResultOutOfRangeError`` if a non-zero value rounds to zero.
    """
    if is_in_range(value):
        return value
    rounded = value.quantize(_SMALLEST_DIGIT, context=decimal_context())
    if not rounded:
        raise ResultOutOfRangeError(TOO_SMALL)
    return rounded


def guard_range(operation: Callable[[], Decimal]) -> Decimal:
    """Run a decimal computation, turning decimal's Overflow into our error."""
    try:
        return operation()
    except Overflow as error:
        raise ResultOutOfRangeError(TOO_LARGE) from error

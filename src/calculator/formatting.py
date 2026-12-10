"""Turn ``Decimal`` results into the strings the user sees."""

from decimal import Decimal

from calculator._decimal import decimal_context, is_in_range
from calculator.errors import InvalidNumberError, ResultOutOfRangeError


def format_result(value: Decimal) -> str:
    """Format a result in plain notation with no trailing zeros, keeping every digit.

    ``Decimal`` keeps details a calculator user doesn't care about: ``5.0`` and ``5``
    are different representations, ``-0`` exists, and some values print as ``1E+2``.
    ``normalize()`` strips trailing zeros and the ``f`` format forces plain notation.
    ``normalize()`` rounds to its context's precision, so it runs in the calculator's
    exact context: never the caller's global one, and never dropping digits.

    Raises ``InvalidNumberError`` for NaN or Infinity and ``ResultOutOfRangeError`` for
    values outside the calculator's range (1E-999999 to 1E+999999).
    """
    if not value.is_finite():
        raise InvalidNumberError("result must be a finite number")
    if not is_in_range(value):
        raise ResultOutOfRangeError("result is outside the calculator's range")
    if value == 0:
        return "0"  # also covers -0, 0.000 and 0E+1000000
    return format(value.normalize(decimal_context()), "f")

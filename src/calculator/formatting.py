"""Turn ``Decimal`` results into the strings the user sees."""

from decimal import Decimal

from calculator.core import decimal_context, require_finite, run_in_range


def format_result(value: Decimal) -> str:
    """Format a result in plain notation with no trailing zeros, keeping every digit.

    ``Decimal`` keeps details a calculator user doesn't care about: ``5.0`` and ``5``
    are different representations, ``-0`` exists, and some values print as ``1E+2``.
    ``normalize()`` strips trailing zeros and the ``f`` format forces plain notation.
    ``normalize()`` rounds to its context's precision, so it runs in the calculator's
    exact context: never the caller's global one, and never dropping digits.

    Raises ``InvalidOperandError`` for NaN or Infinity and ``ResultOutOfRangeError`` for
    values outside the calculator's exponent range.
    """
    require_finite(value, message="result must be a finite number")
    if value == 0:
        return "0"  # also covers -0 and 0.000
    return format(run_in_range(lambda: value.normalize(decimal_context())), "f")

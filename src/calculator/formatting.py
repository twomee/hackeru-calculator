"""Turn ``Decimal`` results into the strings the user sees."""

from decimal import Decimal

from calculator.core import decimal_context, require_finite


def format_result(value: Decimal) -> str:
    """Format a result in plain notation with no trailing zeros.

    ``Decimal`` keeps details a calculator user doesn't care about: ``5.0`` and ``5``
    are different representations, ``-0`` exists, and some values print as ``1E+2``.
    ``normalize()`` strips trailing zeros and the ``f`` format forces plain notation.
    ``normalize()`` rounds to its context's precision, so it gets the calculator's own
    context, not the caller's global one. Values with more than ``core.PRECISION``
    significant digits are therefore rounded; the core never produces such values.

    Raises ``InvalidOperandError`` for NaN or Infinity, which are never valid results.
    """
    require_finite(value, message="result must be a finite number")
    if value == 0:
        return "0"  # also covers -0 and 0.000
    return format(value.normalize(decimal_context()), "f")

from decimal import Decimal, localcontext

import pytest

from calculator.core import Operator, calculate
from calculator.errors import InvalidNumberError, ResultOutOfRangeError
from calculator.formatting import format_result


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("5", "5"),
        ("5.0", "5"),
        ("2.50", "2.5"),
        ("-3", "-3"),
        ("100", "100"),
        ("1E+2", "100"),
        ("0.001", "0.001"),
        ("-0", "0"),
        ("0.000", "0"),
        ("0." + "3" * 28, "0." + "3" * 28),
    ],
)
def test_format_result(value: str, expected: str) -> None:
    assert format_result(Decimal(value)) == expected


def test_large_result_never_uses_scientific_notation() -> None:
    big = calculate(Operator.MULTIPLY, Decimal("9" * 28), Decimal("9"))
    assert format_result(big) == "8" + "9" * 27 + "1"  # exact, plain notation


def test_tiny_result_never_uses_scientific_notation() -> None:
    tiny = calculate(Operator.DIVIDE, Decimal("1"), Decimal("1" + "0" * 30))
    assert format_result(tiny) == "0." + "0" * 29 + "1"


def test_formatting_ignores_global_decimal_context() -> None:
    one_third = calculate(Operator.DIVIDE, Decimal(1), Decimal(3))
    with localcontext() as ctx:
        ctx.prec = 5
        assert format_result(one_third) == "0." + "3" * 28


@pytest.mark.parametrize("bad", ["NaN", "sNaN", "Infinity", "-Infinity"])
def test_format_rejects_non_finite_values(bad: str) -> None:
    with pytest.raises(InvalidNumberError, match="result must be a finite number"):
        format_result(Decimal(bad))


def test_format_keeps_every_digit_of_long_results() -> None:
    assert format_result(Decimal("1" * 40 + ".5")) == "1" * 40 + ".5"


def test_format_reports_out_of_range_value_as_calculator_error() -> None:
    with pytest.raises(ResultOutOfRangeError):
        format_result(Decimal("1E+1000000"))


def test_format_rejects_value_below_range() -> None:
    with pytest.raises(ResultOutOfRangeError):
        format_result(Decimal("1E-2000000"))


def test_format_zero_with_huge_exponent() -> None:
    assert format_result(Decimal("0E+1000000")) == "0"

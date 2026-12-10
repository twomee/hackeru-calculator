from decimal import Decimal

import pytest

from calculator.core import Operator, calculate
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
    out = format_result(big)
    assert "E" not in out
    assert "e" not in out
    assert out.isdigit()


def test_tiny_result_never_uses_scientific_notation() -> None:
    tiny = calculate(Operator.DIVIDE, Decimal("1"), Decimal("1" + "0" * 30))
    assert format_result(tiny) == "0." + "0" * 29 + "1"

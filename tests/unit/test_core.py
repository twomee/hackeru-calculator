from decimal import Decimal, localcontext

import pytest

from calculator.core import Operator, calculate, divide
from calculator.errors import CalculatorError, DivisionByZeroError, ParseError


@pytest.mark.parametrize(
    ("op", "a", "b", "expected"),
    [
        (Operator.ADD, "2", "3", "5"),
        (Operator.ADD, "0.1", "0.2", "0.3"),
        (Operator.ADD, "-2", "-3", "-5"),
        (Operator.SUBTRACT, "2", "5", "-3"),
        (Operator.SUBTRACT, "-2", "-3", "1"),
        (Operator.MULTIPLY, "2.5", "4", "10"),
        (Operator.MULTIPLY, "-3", "0", "0"),
        (Operator.DIVIDE, "10", "4", "2.5"),
        (Operator.DIVIDE, "-9", "3", "-3"),
        (Operator.DIVIDE, "0", "5", "0"),
    ],
)
def test_calculate(op: Operator, a: str, b: str, expected: str) -> None:
    assert calculate(op, Decimal(a), Decimal(b)) == Decimal(expected)


def test_decimal_addition_is_exact() -> None:
    # The reason we use Decimal: with float this is 0.30000000000000004.
    assert str(calculate(Operator.ADD, Decimal("0.1"), Decimal("0.2"))) == "0.3"


def test_divide_by_zero_raises() -> None:
    with pytest.raises(DivisionByZeroError, match="division by zero"):
        divide(Decimal("1"), Decimal("0"))


def test_divide_by_negative_zero_raises() -> None:
    with pytest.raises(DivisionByZeroError):
        divide(Decimal("1"), Decimal("-0"))


def test_one_third_has_28_significant_digits() -> None:
    assert divide(Decimal(1), Decimal(3)) == Decimal("0." + "3" * 28)


def test_result_ignores_global_decimal_context() -> None:
    with localcontext() as ctx:
        ctx.prec = 5
        assert divide(Decimal(1), Decimal(3)) == Decimal("0." + "3" * 28)


def test_errors_share_base_class() -> None:
    assert issubclass(ParseError, CalculatorError)
    assert issubclass(DivisionByZeroError, CalculatorError)


def test_operator_symbols() -> None:
    assert [o.value for o in Operator] == ["+", "-", "*", "/"]

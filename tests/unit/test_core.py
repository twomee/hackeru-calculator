from decimal import Context, Decimal, DefaultContext, Overflow, localcontext

import pytest

from calculator import core
from calculator._decimal import decimal_context
from calculator.core import Operator, calculate, divide
from calculator.errors import (
    CalculatorError,
    DivisionByZeroError,
    InvalidOperandError,
    ParseError,
    ResultOutOfRangeError,
)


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
    assert issubclass(InvalidOperandError, CalculatorError)
    assert issubclass(ResultOutOfRangeError, CalculatorError)


def test_operator_symbols() -> None:
    assert [o.value for o in Operator] == ["+", "-", "*", "/"]


@pytest.mark.parametrize("op", list(Operator))
def test_every_operator_is_implemented(op: Operator) -> None:
    # Guards the dispatch table: a new Operator member without an implementation fails here.
    assert isinstance(calculate(op, Decimal(6), Decimal(3)), Decimal)


@pytest.mark.parametrize("bad", ["NaN", "sNaN", "Infinity", "-Infinity"])
@pytest.mark.parametrize("op", list(Operator))
def test_non_finite_operands_are_rejected(op: Operator, bad: str) -> None:
    with pytest.raises(InvalidOperandError, match="operands must be finite numbers"):
        calculate(op, Decimal(1), Decimal(bad))
    with pytest.raises(InvalidOperandError, match="operands must be finite numbers"):
        calculate(op, Decimal(bad), Decimal(1))


@pytest.mark.parametrize(
    ("op", "a", "b"),
    [
        (Operator.ADD, "9E+999999", "9E+999999"),
        (Operator.SUBTRACT, "-9E+999999", "9E+999999"),
        (Operator.MULTIPLY, "9E+999999", "10"),
        (Operator.DIVIDE, "9E+999999", "0.1"),
    ],
)
def test_overflow_raises_calculator_error(op: Operator, a: str, b: str) -> None:
    with pytest.raises(ResultOutOfRangeError, match="result is too large"):
        calculate(op, Decimal(a), Decimal(b))


def test_each_operation_gets_its_own_context(monkeypatch: pytest.MonkeyPatch) -> None:
    used: list[Context] = []

    def recording_context(*args: int) -> Context:
        ctx = decimal_context(*args)
        used.append(ctx)
        return ctx

    monkeypatch.setattr(core, "decimal_context", recording_context)
    divide(Decimal(1), Decimal(3))  # inexact: sets Inexact/Rounded flags on its context
    divide(Decimal(1), Decimal(3))
    assert len(used) >= 2
    assert len({id(ctx) for ctx in used}) == len(used)  # never the same context twice


def test_overflow_detection_ignores_global_default_context(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(DefaultContext.traps, Overflow, False)
    with pytest.raises(ResultOutOfRangeError):
        calculate(Operator.MULTIPLY, Decimal("9E+999999"), Decimal(10))


def test_exponent_limits_ignore_global_default_context(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(DefaultContext, "Emax", 5)
    assert calculate(Operator.MULTIPLY, Decimal(1_000_000), Decimal(1)) == Decimal(1_000_000)


@pytest.mark.parametrize("bad", ["NaN", "Infinity"])
def test_non_finite_operand_wins_over_division_by_zero(bad: str) -> None:
    with pytest.raises(InvalidOperandError):
        divide(Decimal(bad), Decimal(0))


@pytest.mark.parametrize(
    ("op", "a", "b", "expected"),
    [
        (Operator.MULTIPLY, "9" * 28, "9", "8" + "9" * 27 + "1"),
        (Operator.ADD, "123456789012345678901234567890", "1", "123456789012345678901234567891"),
        (Operator.ADD, "1" + "0" * 29, "1", "1" + "0" * 28 + "1"),
        (Operator.SUBTRACT, "1" + "0" * 40, "0.000001", "9" * 40 + ".999999"),
    ],
)
def test_add_subtract_multiply_are_exact_beyond_28_digits(
    op: Operator, a: str, b: str, expected: str
) -> None:
    assert calculate(op, Decimal(a), Decimal(b)) == Decimal(expected)


def test_multiply_two_1000_digit_numbers_exactly() -> None:
    a, b = int("7" * 1000), int("3" * 999 + "1")
    assert calculate(Operator.MULTIPLY, Decimal(a), Decimal(b)) == Decimal(a * b)


@pytest.mark.parametrize(
    ("op", "a", "b"),
    [
        (Operator.MULTIPLY, "1E-999999", "1E-999999"),
        (Operator.DIVIDE, "1E-999999", "1E+999999"),
    ],
)
def test_underflow_raises_calculator_error(op: Operator, a: str, b: str) -> None:
    with pytest.raises(ResultOutOfRangeError, match="result is too small"):
        calculate(op, Decimal(a), Decimal(b))


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("1E+999999999999", "1"),  # would need a 10^12-digit exact result
        ("1E+1000000", "1"),
        ("1", "1E-1000000"),
        ("0E-999999999999", "1"),  # a zero can still carry a huge exponent
    ],
)
@pytest.mark.parametrize("op", list(Operator))
def test_out_of_range_operands_are_rejected(op: Operator, a: str, b: str) -> None:
    with pytest.raises(InvalidOperandError, match="operands must be within"):
        calculate(op, Decimal(a), Decimal(b))
    with pytest.raises(InvalidOperandError, match="operands must be within"):
        calculate(op, Decimal(b), Decimal(a))


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [
        ("123456789012345678901234567890", "1", "123456789012345678901234567890"),
        ("123456789012345678901234567891", "2", "61728394506172839450617283945.5"),
        ("1", str(2**100), f"{5**100}E-100"),  # terminates after 100 decimal places
    ],
)
def test_terminating_quotients_are_exact(a: str, b: str, expected: str) -> None:
    assert divide(Decimal(a), Decimal(b)) == Decimal(expected)


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [
        ("2", "3", "0.6666666666666666666666666667"),  # rounds up at the 28th digit
        ("1", "7", "0.1428571428571428571428571429"),
        ("10", "3", "3.333333333333333333333333333"),  # 28 significant digits, not decimals
    ],
)
def test_non_terminating_quotients_round_to_28_digits(a: str, b: str, expected: str) -> None:
    assert divide(Decimal(a), Decimal(b)) == Decimal(expected)

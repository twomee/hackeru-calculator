from decimal import Context, Decimal, DefaultContext, Overflow, localcontext

import pytest

from calculator import core
from calculator._decimal import decimal_context
from calculator.core import Operator, calculate, divide
from calculator.errors import (
    CalculatorError,
    DivisionByZeroError,
    InvalidNumberError,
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
    assert issubclass(InvalidNumberError, CalculatorError)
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
    with pytest.raises(InvalidNumberError, match="operands must be finite numbers"):
        calculate(op, Decimal(1), Decimal(bad))
    with pytest.raises(InvalidNumberError, match="operands must be finite numbers"):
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
    with pytest.raises(InvalidNumberError):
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
    ],
)
@pytest.mark.parametrize("op", list(Operator))
def test_out_of_range_operands_are_rejected(op: Operator, a: str, b: str) -> None:
    with pytest.raises(InvalidNumberError, match="operands must be within"):
        calculate(op, Decimal(a), Decimal(b))
    with pytest.raises(InvalidNumberError, match="operands must be within"):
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
        ("1", "300", "0.00" + "3" * 28),  # below 1: 28 significant digits
    ],
)
def test_non_terminating_quotients_below_one_round_to_28_digits(
    a: str, b: str, expected: str
) -> None:
    assert divide(Decimal(a), Decimal(b)) == Decimal(expected)


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [
        ("10", "3", "3." + "3" * 28),
        ("-10", "3", "-3." + "3" * 28),  # the sign doesn't change the digit count
        ("29." + "9" * 34, "3", "10"),  # rounds up to a power of ten
        ("200", "3", "66." + "6" * 27 + "7"),
        # 31 integer digits: rounding to 28 significant digits would print "…333300".
        ("1" + "0" * 29 + "1", "3", "3" * 30 + "." + "6" * 27 + "7"),
        # 9.(27 nines)7666… has one integer digit, though it rounds to 10 at 28 digits.
        ("29." + "9" * 27 + "3", "3", "9." + "9" * 27 + "8"),
    ],
)
def test_non_terminating_quotients_keep_every_integer_digit_plus_28_decimals(
    a: str, b: str, expected: str
) -> None:
    assert divide(Decimal(a), Decimal(b)) == Decimal(expected)


def test_zero_with_huge_exponent_is_just_zero() -> None:
    assert calculate(Operator.ADD, Decimal("0E-999999999999"), Decimal(1)) == Decimal(1)
    assert calculate(Operator.MULTIPLY, Decimal("0E+999999999999"), Decimal(5)) == 0


@pytest.mark.parametrize(
    ("op", "a", "b"),
    [(Operator.MULTIPLY, "0E-999999", "0.1"), (Operator.DIVIDE, "0E-999999", "7E+5")],
)
def test_zero_result_at_range_edge_is_zero(op: Operator, a: str, b: str) -> None:
    assert calculate(op, Decimal(a), Decimal(b)) == 0


@pytest.mark.parametrize(
    ("op", "a", "b", "expected"),
    [
        (Operator.ADD, "1.0E-999999", "0", "1E-999999"),  # trailing zero isn't a digit
        (Operator.MULTIPLY, "5E-999999", "0.2", "1E-999999"),
    ],
)
def test_range_uses_significant_digits(op: Operator, a: str, b: str, expected: str) -> None:
    assert calculate(op, Decimal(a), Decimal(b)) == Decimal(expected)


@pytest.mark.parametrize(
    ("op", "a", "b", "expected"),
    [
        # 3.33...E-999991 keeps the 9 digits that fit above 1E-999999
        (Operator.DIVIDE, "1E-999990", "3", "333333333E-999999"),
        # 1.21E-999998 rounds (half-even) to the range's last digit
        (Operator.MULTIPLY, "1.1E-999998", "1.1", "12E-999999"),
    ],
)
def test_digits_below_range_are_rounded_off(op: Operator, a: str, b: str, expected: str) -> None:
    assert calculate(op, Decimal(a), Decimal(b)) == Decimal(expected)


def test_result_rounding_to_zero_is_too_small() -> None:
    with pytest.raises(ResultOutOfRangeError, match="result is too small"):
        calculate(Operator.MULTIPLY, Decimal("1E-999999"), Decimal("0.1"))


def test_terminating_quotient_with_digits_below_range_is_rounded_to_the_range() -> None:
    # 3.000…003 / 2 = 1.5 + 1.5E-999999 terminates, but its last digit is below the range.
    # Like + - *, it is rounded once to the range's last digit (half-even: …015 → …02),
    # not cut down to 28 digits as if it repeated.
    left = Decimal((0, (3, *[0] * 999_998, 3), -999_999))
    result = divide(left, Decimal(2))
    _, digits, exponent = result.as_tuple()
    assert exponent == -999_999
    assert digits[:2] == (1, 5) and digits[-2:] == (0, 2)


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [
        ("9" * 30 + "E+999970", "1", "9" * 30 + "E+999970"),
        ("4" + "9" * 29 + "E+999970", "0.5", "9" * 29 + "8E+999970"),
    ],
)
def test_long_terminating_quotient_near_the_top_of_the_range_is_exact(
    a: str, b: str, expected: str
) -> None:
    # In range but longer than 28 digits: the 28-digit fast path rounds it up past
    # 1E+999999. Like multiply, division must return the exact value, not "too large".
    assert divide(Decimal(a), Decimal(b)) == Decimal(expected)


def test_quotient_past_the_top_of_the_range_is_still_too_large() -> None:
    # 2.99…9E+999999 / 0.2 = 1.499…95E+1000000: really too large, after the exact path too.
    with pytest.raises(ResultOutOfRangeError, match="too large"):
        divide(Decimal("2" + "9" * 29 + "E+999970"), Decimal("0.2"))

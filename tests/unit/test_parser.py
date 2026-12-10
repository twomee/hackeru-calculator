import re
from decimal import Decimal

import pytest

from calculator.core import Operator
from calculator.errors import ParseError
from calculator.parser import MAX_INPUT_LENGTH, ParsedExpression, parse_expression


@pytest.mark.parametrize(
    ("line", "left", "op", "right"),
    [
        ("2+3", "2", Operator.ADD, "3"),
        ("2 + 3", "2", Operator.ADD, "3"),
        ("2-3", "2", Operator.SUBTRACT, "3"),
        ("-2 - -3", "-2", Operator.SUBTRACT, "-3"),
        ("2.5 * 4", "2.5", Operator.MULTIPLY, "4"),
        ("  10 / 4  ", "10", Operator.DIVIDE, "4"),
        (".5+.5", ".5", Operator.ADD, ".5"),
        ("+3 * 2", "3", Operator.MULTIPLY, "2"),
        ("2. + 1", "2", Operator.ADD, "1"),
        ("2\t+\t3\r\n", "2", Operator.ADD, "3"),
    ],
)
def test_parse_valid(line: str, left: str, op: Operator, right: str) -> None:
    assert parse_expression(line) == ParsedExpression(Decimal(left), op, Decimal(right))


@pytest.mark.parametrize(
    "line",
    [
        "",
        "abc",
        "2 +",
        "+ 3",
        "2 + 3 + 4",
        "2 3",
        "1e5 + 1",
        "nan + 1",
        "inf * 2",
        "\u0663 + 1",  # Arabic-Indic digit three: Python's \d and Decimal() both accept it
        "\uff12 + 2",  # full-width digit two
        "1_000 + 1",  # Decimal() accepts underscores
        "2 + 3 +",
        ". + 1",
    ],
)
def test_parse_rejects_malformed(line: str) -> None:
    with pytest.raises(ParseError, match=r"could not parse .* — expected: <number> <op> <number>"):
        parse_expression(line)


@pytest.mark.parametrize(
    ("line", "op"),
    [("2 $ 3", "$"), ("2 ^ 3", "^"), ("4 % 2", "%"), ("2 x 3", "x"), ("2 ** 3", "**")],
)
def test_parse_unknown_operator(line: str, op: str) -> None:
    with pytest.raises(ParseError, match=re.escape(f"unknown operator '{op}' (use + - * /)")):
        parse_expression(line)


def test_parse_error_quotes_the_stripped_line() -> None:
    with pytest.raises(ParseError, match=re.escape("could not parse 'abc' —")):
        parse_expression("  abc \n")


def test_parse_rejects_too_long_input() -> None:
    with pytest.raises(ParseError, match=r"input too long \(max 1000 characters\)"):
        parse_expression("1" * 10_000 + " + 1")


def test_parse_accepts_input_at_the_length_limit() -> None:
    line = "1" * (MAX_INPUT_LENGTH - 4) + " + 1"
    assert len(line) == MAX_INPUT_LENGTH
    assert parse_expression(line).right == Decimal(1)

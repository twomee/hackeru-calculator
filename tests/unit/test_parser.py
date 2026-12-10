import re
from decimal import Decimal

import pytest

from calculator.core import Operator
from calculator.errors import ParseError
from calculator.parser import MAX_INPUT_LENGTH, ParsedExpression, clean_line, parse_expression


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
    [("2 $ 3", "$"), ("2 ^ 3", "^"), ("4 % 2", "%"), ("2 ** 3", "**")],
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


@pytest.mark.parametrize(
    "line",
    [
        "2\xa0+\xa03",  # non-breaking spaces (pasted from web pages / Word)
        "\xa02 + 3\xa0",
        "\u200b2+3",  # zero-width space
        "2\u200b+3",
        "2\x1c+ 3",  # ASCII file separator counts as whitespace for str.isspace()
        "2 +\u20033",  # em space
    ],
)
def test_unicode_whitespace_is_treated_as_space(line: str) -> None:
    assert parse_expression(line) == ParsedExpression(Decimal(2), Operator.ADD, Decimal(3))


def test_control_characters_are_escaped_in_error_messages() -> None:
    with pytest.raises(ParseError) as error:
        parse_expression("\x1b[31mRED + 1")
    message = str(error.value)
    assert "\x1b" not in message
    assert "'\\x1b[31mRED + 1'" in message


@pytest.mark.parametrize(
    ("line", "symbol", "hint"),
    [
        ("2 \u2212 3", "\u2212", "-"),
        ("2 \u2013 3", "\u2013", "-"),
        ("4 \u00d7 2", "\u00d7", "*"),
        ("4 \u00f7 2", "\u00f7", "/"),
        ("2 x 3", "x", "*"),
        ("2 X 3", "X", "*"),
        ("2 \uff0b 3", "\uff0b", "+"),
        ("6 \u2215 3", "\u2215", "/"),
        ("2 \u2217 3", "\u2217", "*"),
        ("2 \u2010 3", "\u2010", "-"),
        ("2 \u2011 3", "\u2011", "-"),
        ("2 \u2012 3", "\u2012", "-"),
        ("2 \ufe63 3", "\ufe63", "-"),
    ],
)
def test_look_alike_operators_get_a_hint(line: str, symbol: str, hint: str) -> None:
    expected = f"unknown operator '{symbol}' (use + - * /; did you mean '{hint}'?)"
    with pytest.raises(ParseError, match=re.escape(expected)):
        parse_expression(line)


@pytest.mark.parametrize("ending", ["\n", "\r\n", ""])
def test_length_limit_excludes_the_line_ending(ending: str) -> None:
    line = "1" * (MAX_INPUT_LENGTH - 4) + " + 1"
    assert parse_expression(line + ending).right == Decimal(1)


def test_one_character_over_the_limit_is_rejected() -> None:
    with pytest.raises(ParseError, match="input too long"):
        parse_expression("1" * (MAX_INPUT_LENGTH - 3) + " + 1\n")


@pytest.mark.parametrize(
    ("line", "escaped"),
    [
        ("1\u20642 * 3", "\\u2064"),  # INVISIBLE PLUS: deleting it would compute 12 * 3
        ("2\u20623", "\\u2062"),  # INVISIBLE TIMES: deleting it would read 23
        ("\u202e5 - 2", "\\u202e"),  # RIGHT-TO-LEFT OVERRIDE ("Trojan Source")
        ("5 - 2\u2066", "\\u2066"),  # bidi isolate
        ("5\u00ad-3", "\\xad"),  # SOFT HYPHEN: terminals draw it as "-" (looks like 5--3)
        ("1\u00ad5 + 1", "\\xad"),  # looks like 1-5 + 1
        ("5 \u1680-3", "\\u1680"),  # OGHAM SPACE MARK: isspace() but drawn as a dash
        ("5-\u16803", "\\u1680"),
    ],
)
def test_meaningful_invisible_characters_are_rejected_not_deleted(line: str, escaped: str) -> None:
    with pytest.raises(ParseError) as error:
        parse_expression(line)
    assert escaped in str(error.value)  # shown escaped, so the user can see what was there


@pytest.mark.parametrize("char", ["\u200b", "\u200c", "\u200d", "\u2060", "\ufeff"])
def test_harmless_invisible_characters_are_ignored(char: str) -> None:
    assert parse_expression(f"2{char} + 3").right == Decimal(3)


@pytest.mark.parametrize(("line", "hint"), [("\u22125 + 1", "-"), ("2 * \u22123", "-")])
def test_look_alike_in_a_number_gets_a_hint(line: str, hint: str) -> None:
    expected = f"(did you mean '{hint}' instead of '\u2212'?)"
    with pytest.raises(ParseError, match=re.escape(expected)):
        parse_expression(line)


def test_clean_line_normalizes_and_enforces_the_limit() -> None:
    assert clean_line("  QUIT\u200b\xa0\r\n") == "QUIT"
    assert clean_line("\u200b\n") == ""
    with pytest.raises(ParseError, match="input too long"):
        clean_line("quit" + " " * MAX_INPUT_LENGTH)


@pytest.mark.parametrize(
    ("line", "escaped"),
    [
        ("5\ufe0f + 1", "\\ufe0f"),  # variation selector: printable but invisible
        ("5\u034f + 1", "\\u034f"),  # combining grapheme joiner
        ("5\u3164 + 1", "\\u3164"),  # Hangul filler
        ("5\u0301 + 1", "\\u0301"),  # combining acute accent
    ],
)
def test_invisible_but_printable_characters_are_escaped_in_errors(line: str, escaped: str) -> None:
    with pytest.raises(ParseError) as error:
        parse_expression(line)
    assert escaped in str(error.value)


def test_repeated_look_alike_operator_gets_a_hint() -> None:
    with pytest.raises(ParseError, match=re.escape("did you mean '-'?")):
        parse_expression("2 \u2212\u2212 3")


@pytest.mark.parametrize("line", ["2e3 + 1", "1E5 * 2", "2 + 1.5e-3"])
def test_scientific_notation_gets_a_clear_message(line: str) -> None:
    with pytest.raises(
        ParseError, match=re.escape("scientific notation (like 1e5) is not supported")
    ):
        parse_expression(line)


def test_middle_dot_hint_offers_both_meanings() -> None:
    # "·" is multiplication in some notations but a decimal point in others (2·5 = 2.5).
    with pytest.raises(ParseError, match=re.escape("did you mean '*' or '.'?")):
        parse_expression("2 \u00b7 5")

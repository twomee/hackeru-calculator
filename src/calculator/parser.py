"""Turn one line of user input into a ``ParsedExpression``.

Grammar (whitespace around the operator is optional)::

    line   := number op number
    number := optional sign, ASCII digits, optional decimal part   e.g. 3, -3, 2.5, .5, 2.
    op     := + | - | * | /

Validation is done with our own ASCII-only patterns *before* calling ``Decimal()``,
because ``Decimal()`` alone is far more permissive than a calculator user expects: it
accepts ``nan``, ``inf``, ``1e5``, ``1_000`` and non-ASCII digits such as ``٣``.

Whitespace is the one place we are lenient: text pasted from web pages, Word or chat
apps often contains non-breaking or zero-width spaces. Every Unicode space counts as a
space, and a short allowlist of invisible characters that can't change meaning (such as
the zero-width space) is dropped. Other invisible characters (invisible plus, bidi
overrides) can change meaning, so they are rejected, never silently removed.
Input echoed back in error messages has control characters escaped, so a pasted
terminal escape sequence can't recolor or clear the user's terminal.
"""

import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal

from calculator.core import Operator
from calculator.errors import ParseError

MAX_INPUT_LENGTH = 1000
INPUT_TOO_LONG = f"input too long (max {MAX_INPUT_LENGTH} characters)"

# Characters people type or paste instead of an ASCII operator.
_OPERATOR_LOOK_ALIKES = {
    "\u2212": "-",  # minus sign
    "\u2013": "-",  # en dash
    "\u2014": "-",  # em dash
    "\u2010": "-",  # hyphen
    "\u2011": "-",  # non-breaking hyphen
    "\u2012": "-",  # figure dash
    "\ufe63": "-",  # small hyphen-minus
    "\uff0d": "-",  # full-width hyphen-minus
    "\uff0b": "+",  # full-width plus
    "\u00d7": "*",  # multiplication sign
    "x": "*",
    "X": "*",
    "\u2217": "*",  # asterisk operator
    "\u00b7": "*' or '.",  # middle dot: multiplication, or a decimal point (2·5 = 2.5)
    "\uff0a": "*",  # full-width asterisk
    "\u00f7": "/",  # division sign
    "\u2215": "/",  # division slash
    "\uff0f": "/",  # full-width solidus
}

# Invisible characters that can't change what an expression means, so they are dropped.
# Every other invisible "format" character (invisible plus/times, bidi overrides used in
# "Trojan Source" attacks) is kept, so the line fails to parse and the error shows it.
_IGNORED_INVISIBLES = frozenset(
    {
        "\u200b",  # zero-width space
        "\u200c",  # zero-width non-joiner
        "\u200d",  # zero-width joiner
        "\u2060",  # word joiner
        "\ufeff",  # byte-order mark / zero-width no-break space
    }
)
# Judged by how a terminal draws them, not by Unicode category: each of these has
# display width 0. (The soft hyphen U+00AD is deliberately *not* here: terminals draw
# it as "-", so "5<soft hyphen>-3" looks like 5--3 but would compute 5-3.)

# Whitespace that is drawn blank, so treating it as a space can only split tokens.
# An explicit list rather than str.isspace(): U+1680 OGHAM SPACE MARK is "whitespace"
# to Python but is drawn as a dash, so "5 <U+1680>-3" would look like 5--3.
_SPACES = frozenset(
    " \t\n\r\v\f\x1c\x1d\x1e\x1f\x85\xa0\u2028\u2029\u202f\u205f\u3000"
    + "".join(chr(code) for code in range(0x2000, 0x200B))  # en quad .. hair space
)

# Characters Python calls printable that still show as nothing (or blank) on screen.
_BLANK_LOOKING = frozenset({"\u3164", "\u115f", "\u1160", "\uffa0", "\u2800"})
_INVISIBLE_CATEGORIES = frozenset({"Mn", "Me", "Cf"})  # combining marks, format chars
_SCIENTIFIC_NOTATION = re.compile(r"[0-9.][eE][+-]?[0-9]", re.ASCII)

_NUMBER = r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)"
_EXPRESSION = re.compile(rf"(?P<left>{_NUMBER})\s*(?P<op>[+\-*/])\s*(?P<right>{_NUMBER})", re.ASCII)
# Two numbers around something that isn't a valid operator, e.g. "2 $ 3" or "2 ** 3".
_UNKNOWN_OPERATOR = re.compile(rf"{_NUMBER}\s*(?P<op>[^0-9\s.+\-]+)\s*{_NUMBER}", re.ASCII)


@dataclass(frozen=True)
class ParsedExpression:
    """A validated binary operation, ready for ``core.calculate``."""

    left: Decimal
    operator: Operator
    right: Decimal


def clean_line(line: str) -> str:
    """Prepare one raw input line for matching: the single place for input text rules.

    Drops the line ending (it doesn't count toward the length limit), enforces the limit,
    turns any Unicode whitespace into a space, removes harmless invisible characters, and
    strips the ends. Raises ``ParseError`` if the line is too long.
    """
    line = line.rstrip("\r\n")
    if len(line) > MAX_INPUT_LENGTH:
        raise ParseError(INPUT_TOO_LONG)
    return "".join(
        " " if ch in _SPACES else ch for ch in line if ch not in _IGNORED_INVISIBLES
    ).strip(" ")


def _is_hidden(ch: str) -> bool:
    """True for characters that would be invisible, or act on the terminal, if echoed."""
    if not ch.isprintable():
        return True
    return not ch.isascii() and (
        unicodedata.category(ch) in _INVISIBLE_CATEGORIES
        or ch in _BLANK_LOOKING
        or ch.isspace()  # e.g. U+1680, which survives cleaning because it isn't blank
    )


def _for_display(text: str) -> str:
    """Escape hidden characters so the user sees exactly what was typed, and echoed
    input can't drive the terminal (e.g. an ANSI escape sequence)."""
    return "".join(
        ch.encode("unicode_escape").decode("ascii") if _is_hidden(ch) else ch for ch in text
    )


def _unknown_operator_message(op: str) -> str:
    hints = {_OPERATOR_LOOK_ALIKES.get(ch) for ch in op}
    hint = hints.pop() if len(hints) == 1 else None  # e.g. U+2212 once or twice -> "-"
    suggestion = f"; did you mean '{hint}'?" if hint else ""
    return f"unknown operator '{_for_display(op)}' (use + - * /{suggestion})"


def _could_not_parse_message(text: str) -> str:
    message = f"could not parse '{_for_display(text)}' — expected: <number> <op> <number>"
    look_alike = next((ch for ch in text if ch in _OPERATOR_LOOK_ALIKES and ch not in "xX"), None)
    if look_alike is not None:
        hint = _OPERATOR_LOOK_ALIKES[look_alike]
        message += f" (did you mean '{hint}' instead of '{look_alike}'?)"
    return message


def parse_expression(line: str) -> ParsedExpression:
    """Parse one raw input line. Raises ``ParseError`` with a user-facing message."""
    return parse_cleaned(clean_line(line))


def parse_cleaned(text: str) -> ParsedExpression:
    """Parse text that has already been through ``clean_line``."""
    match = _EXPRESSION.fullmatch(text)
    if match is None:
        if _SCIENTIFIC_NOTATION.search(text):
            raise ParseError(
                _could_not_parse_message(text)
                + " (scientific notation (like 1e5) is not supported)"
            )
        unknown = _UNKNOWN_OPERATOR.fullmatch(text)
        if unknown is not None:
            raise ParseError(_unknown_operator_message(unknown["op"]))
        raise ParseError(_could_not_parse_message(text))
    return ParsedExpression(
        left=Decimal(match["left"]),
        operator=Operator(match["op"]),
        right=Decimal(match["right"]),
    )

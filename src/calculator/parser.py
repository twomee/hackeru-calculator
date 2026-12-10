"""Turn one line of user input into a ``ParsedExpression``, in three steps.

1. ``clean_line``: the single place for input text rules (line ending, length limit,
   whitespace, invisible characters). Commands in the CLI go through it too.
2. ``parse_cleaned``: match the grammar below. Numbers are validated with our own
   ASCII-only patterns *before* ``Decimal()``, which on its own accepts ``nan``,
   ``inf``, ``1e5``, ``1_000`` and non-ASCII digits such as ``٣``.
3. On failure, ``_diagnostics`` explains what was wrong.

Grammar (whitespace around the operator is optional)::

    line   := number op number
    number := optional sign, ASCII digits, optional decimal part   e.g. 3, -3, 2.5, .5, 2.
    op     := + | - | * | /

Whitespace is the one place we are lenient, because text pasted from web pages, Word
or chat apps often contains non-breaking or zero-width spaces. Both lenient rules use
explicit allowlists judged by how a terminal draws each character, never by Unicode
category, because a character that *looks* like something (U+1680 and the soft hyphen
look like "-") must not be silently turned into something else.
"""

import re
from dataclasses import dataclass
from decimal import Decimal
from typing import NewType

from calculator._diagnostics import failure_message
from calculator.core import Operator
from calculator.errors import ParseError

MAX_INPUT_LENGTH = 1000
INPUT_TOO_LONG = f"input too long (max {MAX_INPUT_LENGTH} characters)"

# Text that has been through ``clean_line``. A distinct type, so mypy rejects passing
# raw input to ``parse_cleaned`` (which would skip the length limit and whitespace rules).
CleanedLine = NewType("CleanedLine", str)

# Whitespace that is drawn blank, so treating it as a space can only split tokens.
# Not str.isspace(): U+1680 OGHAM SPACE MARK is "whitespace" to Python but is drawn as a
# dash, so "5 <U+1680>-3" would look like 5--3 and silently compute 2.
_SPACES = frozenset(
    " \t\n\r\v\f\x1c\x1d\x1e\x1f\x85\xa0\u2028\u2029\u202f\u205f\u3000"
    + "".join(chr(code) for code in range(0x2000, 0x200B))  # en quad .. hair space
)

# Invisible characters with display width 0, which can't change what an expression means.
# Every other invisible character (invisible plus/times, bidi overrides as in "Trojan
# Source") is kept, so the line fails to parse and the error shows it. The soft hyphen
# U+00AD is deliberately *not* here: terminals draw it as "-".
_IGNORED_INVISIBLES = frozenset(
    {
        "\u200b",  # zero-width space
        "\u200c",  # zero-width non-joiner
        "\u200d",  # zero-width joiner
        "\u2060",  # word joiner
        "\ufeff",  # byte-order mark / zero-width no-break space
    }
)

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


def clean_line(line: str) -> CleanedLine:
    """Prepare one raw input line for matching.

    Drops the line ending (it doesn't count toward the length limit), enforces the limit,
    turns blank-drawn whitespace (``_SPACES``) into a space, removes zero-width characters
    (``_IGNORED_INVISIBLES``), and strips the ends. Raises ``ParseError`` if too long.
    """
    line = line.rstrip("\r\n")
    if len(line) > MAX_INPUT_LENGTH:
        raise ParseError(INPUT_TOO_LONG)
    return CleanedLine(
        "".join(" " if ch in _SPACES else ch for ch in line if ch not in _IGNORED_INVISIBLES).strip(
            " "
        )
    )


def parse_expression(line: str) -> ParsedExpression:
    """Parse one raw input line. Raises ``ParseError`` with a user-facing message."""
    return parse_cleaned(clean_line(line))


def parse_cleaned(text: CleanedLine) -> ParsedExpression:
    """Parse a line that has already been through ``clean_line``."""
    match = _EXPRESSION.fullmatch(text)
    if match is not None:
        return ParsedExpression(
            left=Decimal(match["left"]),
            operator=Operator(match["op"]),
            right=Decimal(match["right"]),
        )
    unknown = _UNKNOWN_OPERATOR.fullmatch(text)
    raise ParseError(failure_message(text, unknown["op"] if unknown else None))

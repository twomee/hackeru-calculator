"""Turn one line of user input into a ``ParsedExpression``.

Grammar (whitespace around the operator is optional)::

    line   := number op number
    number := optional sign, ASCII digits, optional decimal part   e.g. 3, -3, 2.5, .5, 2.
    op     := + | - | * | /

Validation is done with our own ASCII-only patterns *before* calling ``Decimal()``,
because ``Decimal()`` alone is far more permissive than a calculator user expects: it
accepts ``nan``, ``inf``, ``1e5``, ``1_000`` and non-ASCII digits such as ``٣``.

Whitespace is the one place we are lenient: text pasted from web pages, Word or chat
apps often contains non-breaking or zero-width spaces, which can't change what a number
means. Every Unicode space counts as a space and invisible format characters are dropped.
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
    "\u00d7": "*",  # multiplication sign
    "\u00f7": "/",  # division sign
}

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


def _normalize(text: str) -> str:
    """Unicode spaces → ' ', invisible format characters (e.g. zero-width space) removed."""
    return "".join(
        " " if ch.isspace() else ch for ch in text if unicodedata.category(ch) != "Cf"
    ).strip()


def _for_display(text: str) -> str:
    """Escape control characters so echoed input can't drive the terminal."""
    return "".join(
        ch if ch.isprintable() else ch.encode("unicode_escape").decode("ascii") for ch in text
    )


def _unknown_operator_message(op: str) -> str:
    hint = _OPERATOR_LOOK_ALIKES.get(op)
    suggestion = f"; did you mean '{hint}'?" if hint else ""
    return f"unknown operator '{_for_display(op)}' (use + - * /{suggestion})"


def parse_expression(line: str) -> ParsedExpression:
    """Parse ``<number> <op> <number>``. Raises ``ParseError`` with a user-facing message.

    A trailing line ending (``\\n`` or ``\\r\\n``) doesn't count toward the length limit.
    """
    line = line.rstrip("\r\n")
    if len(line) > MAX_INPUT_LENGTH:
        raise ParseError(INPUT_TOO_LONG)
    text = _normalize(line)
    match = _EXPRESSION.fullmatch(text)
    if match is None:
        unknown = _UNKNOWN_OPERATOR.fullmatch(text)
        if unknown is not None:
            raise ParseError(_unknown_operator_message(unknown["op"]))
        raise ParseError(
            f"could not parse '{_for_display(text)}' — expected: <number> <op> <number>"
        )
    return ParsedExpression(
        left=Decimal(match["left"]),
        operator=Operator(match["op"]),
        right=Decimal(match["right"]),
    )

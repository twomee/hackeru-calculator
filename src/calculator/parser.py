"""Turn one line of user input into a ``ParsedExpression``.

Grammar (whitespace around the operator is optional)::

    line   := number op number
    number := optional sign, ASCII digits, optional decimal part   e.g. 3, -3, 2.5, .5, 2.
    op     := + | - | * | /

Validation is done with our own ASCII-only patterns *before* calling ``Decimal()``,
because ``Decimal()`` alone is far more permissive than a calculator user expects: it
accepts ``nan``, ``inf``, ``1e5``, ``1_000`` and non-ASCII digits such as ``٣``.
"""

import re
from dataclasses import dataclass
from decimal import Decimal

from calculator.core import Operator
from calculator.errors import ParseError

MAX_INPUT_LENGTH = 1000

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


def parse_expression(line: str) -> ParsedExpression:
    """Parse ``<number> <op> <number>``. Raises ``ParseError`` with a user-facing message."""
    if len(line) > MAX_INPUT_LENGTH:
        raise ParseError(f"input too long (max {MAX_INPUT_LENGTH} characters)")
    text = line.strip()
    match = _EXPRESSION.fullmatch(text)
    if match is None:
        unknown = _UNKNOWN_OPERATOR.fullmatch(text)
        if unknown is not None:
            raise ParseError(f"unknown operator '{unknown['op']}' (use + - * /)")
        raise ParseError(f"could not parse '{text}' — expected: <number> <op> <number>")
    return ParsedExpression(
        left=Decimal(match["left"]),
        operator=Operator(match["op"]),
        right=Decimal(match["right"]),
    )

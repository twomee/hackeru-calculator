"""Interactive REPL calculator with exact decimal arithmetic."""

from calculator.core import Operator, calculate
from calculator.errors import (
    CalculatorError,
    DivisionByZeroError,
    InvalidNumberError,
    ParseError,
    ResultOutOfRangeError,
)
from calculator.formatting import format_result
from calculator.parser import ParsedExpression, parse_expression

__version__ = "0.1.0"

__all__ = [
    "CalculatorError",
    "DivisionByZeroError",
    "InvalidNumberError",
    "Operator",
    "ParseError",
    "ParsedExpression",
    "ResultOutOfRangeError",
    "__version__",
    "calculate",
    "format_result",
    "parse_expression",
]

"""Interactive REPL: read a line, evaluate it, print the result or a friendly error.

``run`` takes its input and output streams as parameters (dependency injection), so tests
drive a whole session with ``io.StringIO`` instead of a real terminal.
"""

import sys
from typing import TextIO

from calculator.core import calculate
from calculator.errors import CalculatorError
from calculator.formatting import format_result
from calculator.parser import parse_expression

BANNER = "Calculator — type an expression like '2 + 3', 'help' for help, 'quit' to exit."
HELP_TEXT = (
    "Enter one operation per line: <number> <op> <number>\n"
    "Operators: + (add), - (subtract), * (multiply), / (divide)\n"
    "Examples: 2 + 3, -1.5 * 4, 10 / 4\n"
    "Commands: help, quit, exit (or Ctrl-D)"
)
PROMPT = "> "
GOODBYE = "Bye!"

_QUIT_COMMANDS = frozenset({"quit", "exit"})


def evaluate(line: str) -> str:
    """Return the formatted result of one expression. Raises ``CalculatorError``."""
    expression = parse_expression(line)
    result = calculate(expression.operator, expression.left, expression.right)
    return format_result(result)


def run(input_stream: TextIO, output_stream: TextIO) -> int:
    """Run the REPL until quit, EOF or Ctrl-C. Returns the process exit code."""
    print(BANNER, file=output_stream)
    try:
        while True:
            output_stream.write(PROMPT)
            output_stream.flush()
            line = input_stream.readline()
            if not line:  # EOF (Ctrl-D, or end of piped input)
                break
            command = line.strip()
            if not command:
                continue
            if command.lower() in _QUIT_COMMANDS:
                print(GOODBYE, file=output_stream)
                return 0
            if command.lower() == "help":
                print(HELP_TEXT, file=output_stream)
                continue
            try:
                print(evaluate(line), file=output_stream)
            except CalculatorError as error:  # only expected, user-fixable errors
                print(f"Error: {error}", file=output_stream)
    except KeyboardInterrupt:
        pass
    # EOF and Ctrl-C leave the cursor after the prompt: end that line first.
    print(f"\n{GOODBYE}", file=output_stream)
    return 0


def main() -> int:
    """Entry point for ``python -m calculator`` and the ``calc`` script."""
    return run(sys.stdin, sys.stdout)

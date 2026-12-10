"""Interactive REPL: read a line, evaluate it, print the result or a friendly error.

``run`` takes its input and output streams as parameters (dependency injection), so tests
drive a whole session with ``io.StringIO`` instead of a real terminal. ``main`` is the
only code that touches the real stdin/stdout, so terminal and pipe quirks (encodings,
broken pipes) are handled there and nowhere else.
"""

import io
import os
import sys
from typing import TextIO

from calculator.core import calculate
from calculator.errors import CalculatorError
from calculator.formatting import format_result
from calculator.parser import INPUT_TOO_LONG, MAX_INPUT_LENGTH, parse_expression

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
# Read at most this many characters per call: enough for the longest valid line plus
# "\r\n" and one extra character to detect an over-long line, so a huge line is never
# held in memory at once.
_READ_LIMIT = MAX_INPUT_LENGTH + 3
_EXIT_BROKEN_PIPE = 141  # 128 + SIGPIPE, the shell convention for "reader went away"


def _read_line(stream: TextIO) -> tuple[str, bool]:
    """Read one line. Returns ``(line, too_long)``; ``("", False)`` means EOF.

    An over-long line is consumed in bounded chunks and reported as too long.
    """
    line = stream.readline(_READ_LIMIT)
    if len(line) < _READ_LIMIT or line.endswith("\n"):
        return line, False
    while chunk := stream.readline(_READ_LIMIT):
        if chunk.endswith("\n"):
            break
    return line, True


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
            line, too_long = _read_line(input_stream)
            if not line:  # EOF (Ctrl-D, or end of piped input)
                break
            if too_long:
                print(f"Error: {INPUT_TOO_LONG}", file=output_stream)
                continue
            command = line.strip().lower()
            if not command:
                continue
            if command in _QUIT_COMMANDS:
                print(GOODBYE, file=output_stream)
                return 0
            if command == "help":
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
    # Undecodable input bytes become U+FFFD (then "could not parse"), and characters the
    # output encoding can't show become "?", instead of a UnicodeError traceback.
    for stream in (sys.stdin, sys.stdout):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="replace")
    try:
        return run(sys.stdin, sys.stdout)
    except BrokenPipeError:
        # The reader (e.g. `| head -1`) went away. Point stdout at devnull so the
        # interpreter's final flush doesn't raise again, and exit quietly.
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return _EXIT_BROKEN_PIPE

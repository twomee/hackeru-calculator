"""Interactive REPL: read a line, evaluate it, print the result or a friendly error.

``run`` takes its input and output streams as parameters (dependency injection), so tests
drive a whole session with ``io.StringIO`` instead of a real terminal. ``main`` is the
only code that touches the real stdin/stdout, so terminal and pipe quirks (encodings,
broken pipes) are handled there and nowhere else.
"""

import contextlib
import io
import os
import sys
from typing import TextIO

from calculator.core import calculate
from calculator.errors import CalculatorError, ParseError
from calculator.formatting import format_result
from calculator.parser import (
    INPUT_TOO_LONG,
    MAX_INPUT_LENGTH,
    CleanedLine,
    clean_line,
    parse_cleaned,
)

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
# Read at most this many characters per call: the longest valid line plus "\r\n". A read
# that fills the limit without ending in "\n" proves the line is too long, so a huge
# line is never held in memory at once.
_READ_LIMIT = MAX_INPUT_LENGTH + 2
_EXIT_BROKEN_PIPE = 141  # 128 + SIGPIPE, the shell convention for "reader went away"
_EXIT_INTERRUPTED = 130  # 128 + SIGINT


def _read_line(stream: TextIO) -> str | None:
    """Read one line: the text (``""`` means EOF), or ``None`` if it is too long.

    An over-long line is consumed in bounded chunks and never returned, so a caller
    can't accidentally use a truncated line.
    """
    line = stream.readline(_READ_LIMIT)
    if len(line) < _READ_LIMIT or line.endswith("\n"):
        return line
    while chunk := stream.readline(_READ_LIMIT):
        if chunk.endswith("\n"):
            break
    return None


def evaluate(text: CleanedLine) -> str:
    """Return the formatted result of one cleaned line. Raises ``CalculatorError``."""
    expression = parse_cleaned(text)
    result = calculate(expression.operator, expression.left, expression.right)
    return format_result(result)


def run(input_stream: TextIO, output_stream: TextIO) -> int:
    """Run the REPL until quit, EOF or Ctrl-C. Returns the process exit code."""
    print(BANNER, file=output_stream)
    try:
        while True:
            output_stream.write(PROMPT)
            output_stream.flush()
            line = _read_line(input_stream)
            if line == "":  # EOF (Ctrl-D, or end of piped input)
                break
            if line is not None and not line.endswith("\n") and input_stream.isatty():
                # Ctrl-D twice mid-line ends the read without a newline: the terminal
                # shows "> 2+2", so "4" would print as "> 2+24". Start a new line first.
                output_stream.write("\n")
            try:
                if line is None:
                    raise ParseError(INPUT_TOO_LONG)
                text = clean_line(line)  # same input rules as the parser
                command = text.lower()
                if not command:
                    continue
                if command in _QUIT_COMMANDS:
                    print(GOODBYE, file=output_stream)
                    return 0
                if command == "help":
                    print(HELP_TEXT, file=output_stream)
                    continue
                print(evaluate(text), file=output_stream)
            except CalculatorError as error:  # only expected, user-fixable errors
                print(f"Error: {error}", file=output_stream)
    except KeyboardInterrupt:
        pass
    # EOF and Ctrl-C leave the cursor after the prompt: end that line first.
    print(f"\n{GOODBYE}", file=output_stream)
    return 0


def _fail(message: str) -> int:
    if sys.stderr is not None:  # never put an error line into the data stream (stdout)
        print(f"error: {message}", file=sys.stderr)
    return 1


def _silence_stdout() -> None:
    """Point stdout at devnull so the interpreter's final flush can't raise again."""
    with contextlib.suppress(OSError, ValueError):
        devnull = os.open(os.devnull, os.O_WRONLY)
        os.dup2(devnull, sys.stdout.fileno())
        os.close(devnull)


def main() -> int:
    """Entry point for ``python -m calculator`` and the ``calc`` script.

    The only code that touches the real stdin/stdout. Environment failures (closed or
    unwritable streams, a reader that went away) end with one line on stderr and a
    non-zero exit code, never a traceback.
    """
    # A stream closed by the shell (`<&-`, `>&-`) is None in Python.
    if sys.stdin is None:
        return _fail("no standard input")
    if sys.stdout is None:
        return _fail("no standard output")
    # Undecodable input bytes become U+FFFD (then "could not parse"), and characters the
    # output encoding can't show become "?", instead of a UnicodeError traceback.
    for stream in (sys.stdin, sys.stdout):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="replace")
    try:
        code = run(sys.stdin, sys.stdout)
        sys.stdout.flush()  # surface a closed pipe here, not at interpreter shutdown
        return code
    except KeyboardInterrupt:  # a second Ctrl-C, e.g. while saying goodbye
        return _EXIT_INTERRUPTED
    except BrokenPipeError:
        # The reader (e.g. `| head -1`) went away: that's normal, so exit quietly.
        _silence_stdout()
        return _EXIT_BROKEN_PIPE
    except OSError as error:  # e.g. disk full when stdout is a file, unreadable stdin
        _silence_stdout()
        return _fail(f"input/output error: {error.strerror or error}")

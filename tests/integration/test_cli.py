import io
import runpy
import subprocess
import sys

import pytest

import calculator
from calculator.cli import BANNER, GOODBYE, HELP_TEXT, run


def session(text: str) -> str:
    """Run a full REPL session on scripted input and return everything it printed."""
    out = io.StringIO()
    assert run(io.StringIO(text), out) == 0
    return out.getvalue()


def test_happy_path() -> None:
    out = session("0.1 + 0.2\n7 / 2\nquit\n")
    assert out == f"{BANNER}\n> 0.3\n> 3.5\n> {GOODBYE}\n"


def test_errors_are_reported_and_the_session_continues() -> None:
    out = session("10 / 0\n2 $ 3\nabc\n2 + 2\nquit\n")
    assert "> Error: division by zero\n" in out
    assert "> Error: unknown operator '$' (use + - * /)\n" in out
    assert "> Error: could not parse 'abc' — expected: <number> <op> <number>\n" in out
    assert out.endswith("> 4\n> Bye!\n")


def test_too_long_input_is_an_error() -> None:
    assert "> Error: input too long (max 1000 characters)\n" in session("1" * 2000 + "\nquit\n")


def test_help() -> None:
    assert session("help\nquit\n") == f"{BANNER}\n> {HELP_TEXT}\n> {GOODBYE}\n"


@pytest.mark.parametrize("cmd", ["quit", "exit", "QUIT", "  exit  ", "Help"])
def test_commands_are_case_and_space_insensitive(cmd: str) -> None:
    out = session(f"{cmd}\nquit\n")
    if cmd.strip().lower() == "help":
        assert HELP_TEXT in out
    else:
        assert out == f"{BANNER}\n> {GOODBYE}\n"


def test_blank_and_whitespace_lines_reprompt() -> None:
    assert session("\n   \n2 + 2\nquit\n") == f"{BANNER}\n> > > 4\n> {GOODBYE}\n"


def test_eof_exits_cleanly() -> None:
    assert session("2 + 2\n") == f"{BANNER}\n> 4\n> \n{GOODBYE}\n"


def test_last_line_without_newline_is_still_evaluated() -> None:
    assert session("2 + 2") == f"{BANNER}\n> 4\n> \n{GOODBYE}\n"


def test_windows_line_endings() -> None:
    assert session("2 + 3\r\nquit\r\n") == f"{BANNER}\n> 5\n> {GOODBYE}\n"


def test_ctrl_c_exits_cleanly() -> None:
    class Interrupting(io.StringIO):
        def readline(self, size: int | None = -1, /) -> str:
            raise KeyboardInterrupt

    out = io.StringIO()
    assert run(Interrupting(), out) == 0
    assert out.getvalue() == f"{BANNER}\n> \n{GOODBYE}\n"


def test_package_exports_public_api() -> None:
    for name in [
        "Operator",
        "calculate",
        "parse_expression",
        "format_result",
        "CalculatorError",
        "ParseError",
        "DivisionByZeroError",
        "InvalidNumberError",
        "ResultOutOfRangeError",
    ]:
        assert hasattr(calculator, name), name


def test_python_dash_m_end_to_end() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "calculator"],
        input="6 * 7\n10 / 0\nquit\n",
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    assert "> 42\n" in result.stdout
    assert "> Error: division by zero\n" in result.stdout
    assert result.stderr == ""


def test_module_entry_point_uses_stdin_and_stdout(monkeypatch: pytest.MonkeyPatch) -> None:
    out = io.StringIO()
    monkeypatch.setattr(sys, "stdin", io.StringIO("1 / 4\nquit\n"))
    monkeypatch.setattr(sys, "stdout", out)
    with pytest.raises(SystemExit) as exit_info:
        runpy.run_module("calculator", run_name="__main__")
    assert exit_info.value.code == 0
    assert "> 0.25\n" in out.getvalue()

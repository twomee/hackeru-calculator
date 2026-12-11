import io
import os
import runpy
import signal
import subprocess
import sys
from pathlib import Path

import pytest

import calculator
from calculator import cli
from calculator.cli import BANNER, GOODBYE, HELP_TEXT, run
from calculator.parser import MAX_INPUT_LENGTH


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


@pytest.mark.parametrize("cmd", ["quit", "exit", "QUIT", "  exit  ", "Exit\xa0"])
def test_quit_commands_are_case_and_space_insensitive(cmd: str) -> None:
    assert session(f"{cmd}\n2 + 2\n") == f"{BANNER}\n> {GOODBYE}\n"


@pytest.mark.parametrize("cmd", ["Help", " HELP "])
def test_help_command_is_case_and_space_insensitive(cmd: str) -> None:
    assert HELP_TEXT in session(f"{cmd}\nquit\n")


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
        def readline(self, size: int = -1, /) -> str:  # type: ignore[override]  # as in typeshed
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
        "ParsedExpression",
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


def expression_of_length(n: int) -> str:
    return "1" * (n - 4) + " + 1"


@pytest.mark.parametrize("ending", ["\n", "\r\n"])
def test_cli_accepts_exactly_the_maximum_length(ending: str) -> None:
    out = session(expression_of_length(MAX_INPUT_LENGTH) + ending + "quit\n")
    assert f"> {'1' * (MAX_INPUT_LENGTH - 5)}2\n" in out  # 11...1 + 1 = 11...12


def test_cli_rejects_one_character_over_the_maximum() -> None:
    out = session(expression_of_length(MAX_INPUT_LENGTH + 1) + "\nquit\n")
    assert "> Error: input too long (max 1000 characters)\n" in out


def test_huge_line_is_rejected_and_the_session_continues() -> None:
    out = session("9" * 1_000_000 + "\n2 + 2\nquit\n")
    assert out == (f"{BANNER}\n> Error: input too long (max 1000 characters)\n> 4\n> {GOODBYE}\n")


def test_huge_line_starting_with_a_command_is_still_too_long() -> None:
    out = session("quit" + " " * 5000 + "x\n2 + 2\nquit\n")
    assert "> Error: input too long" in out
    assert "> 4\n" in out


def run_module(stdin: bytes) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        [sys.executable, "-m", "calculator"],
        input=stdin,
        capture_output=True,
        timeout=30,
        check=False,
        env={**os.environ, "PYTHONIOENCODING": "", "LC_ALL": "C.UTF-8"},
    )


def test_invalid_utf8_input_is_an_error_not_a_traceback() -> None:
    result = run_module(b"2 + 2\n\xff\xfe + 1\n3 + 3\nquit\n")
    assert result.returncode == 0
    assert result.stderr == b""
    stdout = result.stdout.decode()
    assert "> 4\n" in stdout
    assert "> Error: could not parse" in stdout
    assert "> 6\n" in stdout


def test_ascii_only_stdout_does_not_crash() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "calculator"],
        input=b"2 + 2\nquit\n",
        capture_output=True,
        timeout=30,
        check=False,
        env={**os.environ, "PYTHONIOENCODING": "ascii"},
    )
    assert result.returncode == 0
    assert result.stderr == b""
    assert b"> 4\n" in result.stdout


def test_broken_pipe_exits_quietly(tmp_path: Path) -> None:
    script = tmp_path / "input.txt"
    script.write_text("2 + 2\n" * 200_000)  # far more output than a pipe buffer holds
    with script.open("rb") as stdin:
        process = subprocess.Popen(
            [sys.executable, "-m", "calculator"],
            stdin=stdin,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        assert process.stdout is not None
        try:
            process.stdout.readline()  # like `| head -1`
            process.stdout.close()
            _, stderr = process.communicate(timeout=30)
        finally:
            process.kill()  # never leave a stray process behind if the test fails
    assert stderr == b""
    assert process.returncode == 141  # 128 + SIGPIPE, the shell convention


def shell(command: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["sh", "-c", command],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
        env={**os.environ, "PY": sys.executable},
    )


@pytest.mark.parametrize(
    ("redirect", "message"),
    [("<&-", "no standard input"), (">&-", "no standard output")],
)
def test_closed_stdio_gives_one_line_error(redirect: str, message: str) -> None:
    result = shell(f'echo "2 + 2" | "$PY" -m calculator {redirect}')
    assert result.returncode == 1
    assert result.stderr.strip() == f"error: {message}"


@pytest.mark.skipif(not Path("/dev/full").exists(), reason="needs /dev/full")
def test_unwritable_stdout_gives_one_line_error() -> None:
    result = shell('echo "2 + 2" | "$PY" -m calculator > /dev/full')
    assert result.returncode == 1
    assert result.stderr.startswith("error: input/output error:")
    assert len(result.stderr.strip().splitlines()) == 1


def test_real_sigint_exits_cleanly() -> None:
    process = subprocess.Popen(
        [sys.executable, "-m", "calculator"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert process.stdout is not None
    try:
        process.stdout.readline()  # the banner: the REPL is now waiting for input
        process.send_signal(signal.SIGINT)
        stdout, stderr = process.communicate(timeout=30)
    finally:
        process.kill()  # never leave a stray process behind if the test fails
    assert process.returncode == 0
    assert stderr == ""
    assert stdout.endswith(f"{GOODBYE}\n")


@pytest.mark.parametrize("line", ["quit" + " " * 997, " " * 1001])
def test_cli_applies_the_same_length_limit_to_every_line(line: str) -> None:
    out = session(line + "\n2 + 2\nquit\n")
    assert "> Error: input too long (max 1000 characters)\n" in out
    assert "> 4\n" in out


@pytest.mark.parametrize("line", ["\u200b", "\u200b\xa0 "])
def test_invisible_only_line_is_blank(line: str) -> None:
    assert session(f"{line}\nquit\n") == f"{BANNER}\n> > {GOODBYE}\n"


@pytest.mark.parametrize("cmd", ["quit\u200b", "\ufeffexit"])
def test_commands_ignore_harmless_invisible_characters(cmd: str) -> None:
    assert session(f"{cmd}\n") == f"{BANNER}\n> {GOODBYE}\n"


def test_huge_last_line_without_newline() -> None:
    assert session("9" * 5000) == (
        f"{BANNER}\n> Error: input too long (max 1000 characters)\n> \n{GOODBYE}\n"
    )


def test_unreadable_stdin_gives_a_neutral_io_error() -> None:
    result = shell('"$PY" -m calculator 0>>/dev/null')  # stdin opened write-only
    assert result.returncode == 1
    assert result.stderr.startswith("error: input/output error:")
    assert len(result.stderr.strip().splitlines()) == 1


def test_reader_closing_before_goodbye_still_exits_quietly() -> None:
    # Like `(printf '2+2\\n'; sleep 1; printf 'quit\\n') | calc | head -n 2`.
    process = subprocess.Popen(
        [sys.executable, "-m", "calculator"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert process.stdin is not None and process.stdout is not None
    try:
        process.stdin.write(b"2 + 2\n")
        process.stdin.flush()
        process.stdout.readline()  # banner
        assert process.stdout.readline() == b"> 4\n"
        process.stdout.close()  # the reader goes away
        process.stdin.write(b"quit\n")
        process.stdin.close()
        returncode = process.wait(timeout=30)
        assert process.stderr is not None
        stderr = process.stderr.read()
    finally:
        process.kill()
    assert stderr == b""
    assert returncode == 141


def test_second_ctrl_c_during_goodbye_exits_quietly(monkeypatch: pytest.MonkeyPatch) -> None:
    class InterruptOnGoodbye(io.StringIO):
        def write(self, text: str, /) -> int:
            if GOODBYE in text:
                raise KeyboardInterrupt  # a second Ctrl-C while saying goodbye
            return super().write(text)

    class Interrupting(io.StringIO):
        def readline(self, size: int = -1, /) -> str:  # type: ignore[override]  # as in typeshed
            raise KeyboardInterrupt

    monkeypatch.setattr(sys, "stdin", Interrupting())
    monkeypatch.setattr(sys, "stdout", InterruptOnGoodbye())
    assert cli.main() == 130  # 128 + SIGINT


class FakeTerminal(io.StringIO):
    def isatty(self) -> bool:
        return True


def test_ctrl_d_mid_line_on_a_terminal_starts_a_new_line() -> None:
    # Typing "2+2" then Ctrl-D: the terminal shows "> 2+2" with no newline. Printing "4"
    # right after would read as "> 2+24".
    out = io.StringIO()
    assert run(FakeTerminal("2+2"), out) == 0
    assert out.getvalue() == f"{BANNER}\n> \n4\n> \n{GOODBYE}\n"


def test_error_line_is_not_written_to_stdout_when_stderr_is_closed() -> None:
    result = shell('echo "2 + 2" | "$PY" -m calculator <&- 2>&-')
    assert result.returncode == 1
    assert "error:" not in result.stdout


def test_lines_are_read_in_bounded_chunks() -> None:
    # "Never held in memory whole": every read must ask for a bounded number of characters.
    class RecordingStream(io.StringIO):
        sizes: list[int]

        def readline(self, size: int = -1, /) -> str:  # type: ignore[override]  # as in typeshed
            self.sizes.append(size)
            return super().readline(size)

    stream = RecordingStream("9" * 50_000 + "\n2 + 2\nquit\n")
    stream.sizes = []
    run(stream, io.StringIO())
    assert stream.sizes
    assert all(size is not None and 0 < size <= MAX_INPUT_LENGTH + 2 for size in stream.sizes)

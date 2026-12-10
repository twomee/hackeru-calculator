# Calculator Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Python REPL calculator (`a op b`, exact decimals) with full tests, professional tooling, and a submission package (README, transcript, ZIP ≤ 5 MB) for the HackerU AI program exam.

**Architecture:** Three layers with inward-only dependencies: `cli` → `parser` → `core` (+ `formatting`, `errors`). The core is pure `Decimal` arithmetic, the parser turns one text line into a `ParsedExpression`, the CLI is a loop with injected I/O streams. Dev tooling (`tools/`) exports the Claude Code transcript and builds the ZIP.

**Tech Stack:** Python ≥ 3.10 (stdlib only at runtime), pytest + pytest-cov, Ruff, mypy (strict), pre-commit, Gitleaks, Trivy, GitHub Actions, Dependabot.

**Spec:** `docs/superpowers/specs/2026-12-10-calculator-design.md`

## Global Constraints

- Python `>=3.10`; CI matrix 3.10, 3.11, 3.12, 3.13.
- No runtime dependencies. Dev deps live in `[project.optional-dependencies] dev`.
- `src/` layout, package name `calculator`, distribution name `hackeru-calculator`.
- Coverage threshold **90%** on `src/calculator` (`--cov-fail-under=90`).
- mypy `strict = true` over `src/` and `tools/`.
- Pre-commit hooks must finish in < 10 s.
- Never commit to `main` after Task 0. One branch + GitHub issue + PR per PR group below. Branch names `<issue#>-<slug>`, commit messages start with `#<issue>`. Claude opens PRs and stops; **the user reviews and merges**.
- Every commit ends with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`; every PR body ends with `🤖 Generated with [Claude Code](https://claude.com/claude-code)`.
- CLI never shows a traceback for user input; only `CalculatorError` is caught.
- Error copy (exact; *after the PR #8 reviews, look-alike operators also get a `; did you mean '<op>'?` hint and scientific notation an explicit note: see spec §6*): `Error: division by zero`, `Error: unknown operator '<op>' (use + - * /)`, `Error: could not parse '<line>' — expected: <number> <op> <number>`, `Error: input too long (max 1000 characters)`.

## Review Focus

1. **Non-ASCII digits** (`٣ + 1`, full-width `２ + 2`) → rejected with the "could not parse" error, not silently computed (Python's `\d` and `Decimal()` both accept them). Pinned in Task 4.
2. **Huge input** (a 10 000-digit number) → `input too long` error immediately, no slow parse. Pinned in Task 4.
3. **Results beyond 28 significant digits** (`9999999999999999999999999999 * 9`) → printed in plain notation, never containing `E`. Pinned in Task 3.
4. **Windows line endings and tabs** (`"2\t+\t3\r\n"`) → parsed normally. Pinned in Tasks 4 and 5.
5. **Command variants** (`QUIT`, `  exit  `, whitespace-only line) → exit / silently reprompt. Pinned in Task 5.

## PR groups

| PR | Issue title | Tasks |
|---|---|---|
| 1 | Project scaffold, tooling and CI | 1 |
| 2 | Arithmetic core and result formatting | 2, 3 |
| 3 | Expression parser and interactive CLI | 4, 5 |
| 4 | README, transcript export and submission packaging | 6, 7, 8 |

Before each group: `git switch main && git pull && git switch -c <issue#>-<slug>`. After each group: push, `gh pr create` (body: what/why, `Closes #<issue>`, test evidence), confirm CI green, then **stop for user review**.

---

### Task 0: Repository bootstrap

**Files:** Create `.gitignore` (Python template + `dist/`, `.venv/`, `.coverage`, `htmlcov/`, `TRANSCRIPT.txt`, `*.zip`); spec and plan already exist.

- [ ] **Step 1:** `git init -b main`, commit `.gitignore`, spec and plan: `docs: add calculator design spec and implementation plan`.
- [ ] **Step 2:** `gh repo create twomee/hackeru-calculator --public --source . --push --description "HackerU AI program exam: Python REPL calculator"`. Expected: repo URL printed, `main` pushed.
- [ ] **Step 3:** Create the four issues from the PR-groups table with `gh issue create`; record their numbers (expected `#1`–`#4`).
- [ ] **Step 4:** Enable branch protection on `main` requiring the CI check — *ask the user first* (account setting change).

---

### Task 1: Scaffold, tooling and CI  (PR 1)

**Files:**
- Create: `pyproject.toml`, `src/calculator/__init__.py`, `tests/__init__.py`, `tests/unit/__init__.py`, `tests/integration/__init__.py`, `tests/unit/test_package.py`
- Create: `.pre-commit-config.yaml`, `.github/workflows/ci.yml`, `.github/workflows/security.yml`, `.github/dependabot.yml`
- Create: `docs/adr/0001-decimal-arithmetic.md`, `docs/adr/0002-single-operation-repl.md`

**Interfaces:**
- Produces: `calculator.__version__: str = "0.1.0"`; console script `calc = "calculator.cli:main"` (target arrives in Task 5); dev install `pip install -e ".[dev]"`.

- [ ] **Step 1: Failing test** `tests/unit/test_package.py`:

```python
import calculator


def test_package_exposes_version():
    assert calculator.__version__ == "0.1.0"
```

- [ ] **Step 2:** Run `pytest tests/unit/test_package.py -v` → FAIL (`ModuleNotFoundError` / no pyproject).
- [ ] **Step 3: `pyproject.toml`** — setuptools build backend; dev extras: `pytest`, `pytest-cov`, `ruff`, `mypy`, `pre-commit`, `build`. `[tool.pytest.ini_options]`: `testpaths=["tests"]`, `addopts="--cov=calculator --cov-report=term-missing --cov-fail-under=90"`. `[tool.ruff]`: `line-length=100`, `target-version="py310"`, lint select `E,F,W,I,B,UP,SIM,N,RUF`. `[tool.mypy]`: `strict=true`, `files=["src","tools"]`. Then `src/calculator/__init__.py` with `__version__`.
- [ ] **Step 4:** `python -m venv .venv && . .venv/bin/activate && pip install -e ".[dev]" && pytest` → PASS, coverage 100%.
- [ ] **Step 5: Pre-commit** — hooks: `pre-commit-hooks` (trailing-whitespace, end-of-file-fixer, check-yaml, check-toml, check-added-large-files), `ruff` (`--fix`), `ruff-format`, `gitleaks`. Pin each `rev` to its current latest release. Run `pre-commit install && time pre-commit run --all-files` → all pass, < 10 s.
- [ ] **Step 6: CI** `ci.yml` on `push: main` and `pull_request`: job `quality` (ruff check, ruff format --check, mypy), job `test` (matrix 3.10–3.13, `pytest`), job `build` (`python -m build`, then `pip install dist/*.whl` and `python -c "import calculator"`). `security.yml` on `pull_request`, `push: main` and `schedule: cron "0 6 * * 1"`: Gitleaks action + `aquasecurity/trivy-action` in `fs` mode with `exit-code: 1` for HIGH/CRITICAL. Pin actions to release tags.
- [ ] **Step 7: Dependabot** — ecosystems `pip` (directory `/`) and `github-actions`, weekly.
- [ ] **Step 8: ADRs** — short Context / Decision / Consequences docs for Decimal-over-float/Fraction and for the single-operation REPL scope (content from spec §4).
- [ ] **Step 9:** `pre-commit run --all-files && pytest && python -m build` → all pass. Commit `#1 scaffold project, tooling and CI`, push, open PR, verify CI green, **stop for review**.

---

### Task 2: Errors and arithmetic core  (PR 2)

**Files:** Create `src/calculator/errors.py`, `src/calculator/core.py`, `tests/unit/test_core.py`.

**Interfaces:**
- Produces (`errors.py`): `class CalculatorError(Exception)`, `class ParseError(CalculatorError)`, `class DivisionByZeroError(CalculatorError)`.
- Produces (`core.py`): `class Operator(Enum)` with `ADD = "+"`, `SUBTRACT = "-"`, `MULTIPLY = "*"`, `DIVIDE = "/"`; `add/subtract/multiply/divide(left: Decimal, right: Decimal) -> Decimal`; `calculate(operator: Operator, left: Decimal, right: Decimal) -> Decimal`.

- [ ] **Step 1: Failing tests** `tests/unit/test_core.py` (parametrize where natural):

```python
@pytest.mark.parametrize(
    ("op", "a", "b", "expected"),
    [
        (Operator.ADD, "2", "3", "5"),
        (Operator.ADD, "0.1", "0.2", "0.3"),
        (Operator.ADD, "-2", "-3", "-5"),
        (Operator.SUBTRACT, "2", "5", "-3"),
        (Operator.SUBTRACT, "-2", "-3", "1"),
        (Operator.MULTIPLY, "2.5", "4", "10"),
        (Operator.MULTIPLY, "-3", "0", "0"),
        (Operator.DIVIDE, "10", "4", "2.5"),
        (Operator.DIVIDE, "-9", "3", "-3"),
        (Operator.DIVIDE, "0", "5", "0"),
    ],
)
def test_calculate(op, a, b, expected):
    assert calculate(op, Decimal(a), Decimal(b)) == Decimal(expected)


def test_divide_by_zero_raises():
    with pytest.raises(DivisionByZeroError, match="division by zero"):
        divide(Decimal("1"), Decimal("0"))


def test_divide_by_negative_zero_raises():  # Decimal("-0") == 0
    with pytest.raises(DivisionByZeroError):
        divide(Decimal("1"), Decimal("-0"))


def test_one_third_has_28_significant_digits():
    assert divide(Decimal(1), Decimal(3)) == Decimal("0." + "3" * 28)


def test_result_ignores_global_decimal_context():
    with localcontext() as ctx:
        ctx.prec = 5
        assert divide(Decimal(1), Decimal(3)) == Decimal("0." + "3" * 28)


def test_errors_share_base_class():
    assert issubclass(ParseError, CalculatorError)
    assert issubclass(DivisionByZeroError, CalculatorError)


def test_operator_symbols():
    assert [o.value for o in Operator] == ["+", "-", "*", "/"]
```

- [ ] **Step 2:** `pytest tests/unit/test_core.py -v` → FAIL (import error).
- [ ] **Step 3:** Implement. *(Updated after PR #7 reviews.)* Decimal plumbing lives in the private `calculator/_decimal.py`: fresh, fully pinned contexts (`decimal_context(precision=MAX_PREC)`; `range_rounding_context(p)` whose Etiny is 1E-999999), `valid_operands` (finite and in range by significant digits, else `InvalidNumberError`; returns operands without trailing zeros), `fit_to_range` (rounds digits below 1E-999999 once; rounds-to-zero → "too small"), `guard_range` (Overflow → `ResultOutOfRangeError`). `+ - *` are exact; `/` is exact when the quotient terminates (28-digit fast path, then a bounded-precision check), else rounded to `DIVISION_PRECISION = 28`. `divide` validates operands before its zero check. `calculate` dispatches through a dict.
- [ ] **Step 4:** `pytest tests/unit/test_core.py -v` → PASS; `mypy` and `ruff check` clean.
- [ ] **Step 5:** Commit `#2 add arithmetic core with exact decimal operations`.

---

### Task 3: Result formatting  (PR 2)

**Files:** Create `src/calculator/formatting.py`, `tests/unit/test_formatting.py`.

**Interfaces:**
- Produces: `format_result(value: Decimal) -> str`.

- [ ] **Step 1: Failing tests:**

```python
@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("5", "5"),
        ("5.0", "5"),
        ("2.50", "2.5"),
        ("-3", "-3"),
        ("100", "100"),
        ("1E+2", "100"),
        ("0.001", "0.001"),
        ("-0", "0"),
        ("0.000", "0"),
        ("0." + "3" * 28, "0." + "3" * 28),
    ],
)
def test_format_result(value, expected):
    assert format_result(Decimal(value)) == expected


def test_large_result_never_uses_scientific_notation():  # Review Focus 3
    big = calculate(Operator.MULTIPLY, Decimal("9" * 28), Decimal("9"))
    out = format_result(big)
    assert "E" not in out and "e" not in out
    assert out.isdigit()
```

- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement: return `"0"` when `value == 0` (normalizes `-0`); otherwise `format(value.normalize(), "f")` (normalize strips trailing zeros; the `f` format forces plain notation for both `1E+2` and big products).
- [ ] **Step 4:** `pytest` (whole suite) → PASS, coverage ≥ 90%.
- [ ] **Step 5:** Commit `#2 add result formatting`, push, open PR 2, verify CI, **stop for review**.

---

### Task 4: Expression parser  (PR 3)

**Files:** Create `src/calculator/parser.py`, `tests/unit/test_parser.py`.

**Interfaces:**
- Consumes: `Operator`, `ParseError`.
- Produces: `@dataclass(frozen=True) class ParsedExpression: left: Decimal; operator: Operator; right: Decimal`; `parse_expression(line: str) -> ParsedExpression`; `MAX_INPUT_LENGTH: int = 1000`.

- [ ] **Step 1: Failing tests:**

```python
@pytest.mark.parametrize(
    ("line", "left", "op", "right"),
    [
        ("2+3", "2", Operator.ADD, "3"),
        ("2 + 3", "2", Operator.ADD, "3"),
        ("2-3", "2", Operator.SUBTRACT, "3"),
        ("-2 - -3", "-2", Operator.SUBTRACT, "-3"),
        ("2.5 * 4", "2.5", Operator.MULTIPLY, "4"),
        ("  10 / 4  ", "10", Operator.DIVIDE, "4"),
        (".5+.5", ".5", Operator.ADD, ".5"),
        ("+3 * 2", "3", Operator.MULTIPLY, "2"),
        ("2\t+\t3\r\n", "2", Operator.ADD, "3"),  # Review Focus 4
    ],
)
def test_parse_valid(line, left, op, right):
    assert parse_expression(line) == ParsedExpression(Decimal(left), op, Decimal(right))


@pytest.mark.parametrize(
    "line",
    [
        "abc",
        "2 +",
        "+ 3",
        "2 + 3 + 4",
        "1e5 + 1",
        "nan + 1",
        "inf * 2",
        "2 3",
        "٣ + 1",
        "２ + 2",  # Review Focus 1
    ],
)
def test_parse_rejects_malformed(line):
    with pytest.raises(ParseError, match=r"could not parse .* — expected: <number> <op> <number>"):
        parse_expression(line)


@pytest.mark.parametrize(
    ("line", "op"), [("2 $ 3", "$"), ("2 ^ 3", "^"), ("4 % 2", "%"), ("2 x 3", "x")]
)
def test_parse_unknown_operator(line, op):
    with pytest.raises(ParseError, match=re.escape(f"unknown operator '{op}' (use + - * /)")):
        parse_expression(line)


def test_parse_rejects_too_long_input():  # Review Focus 2
    with pytest.raises(ParseError, match=r"input too long \(max 1000 characters\)"):
        parse_expression("1" * 10_000 + " + 1")
```

- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement. Length check first (`len(line) > MAX_INPUT_LENGTH`). Then match the stripped line against regexes compiled with `re.ASCII`, using `[0-9]` (never `\d`, which accepts non-ASCII digits):

```python
_NUMBER = r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)"
_EXPRESSION = re.compile(rf"(?P<left>{_NUMBER})\s*(?P<op>[+\-*/])\s*(?P<right>{_NUMBER})", re.ASCII)
_UNKNOWN_OP = re.compile(rf"{_NUMBER}\s*(?P<op>[^0-9\s.+\-]+)\s*{_NUMBER}", re.ASCII)
```

  Use `fullmatch`. On no `_EXPRESSION` match, a `_UNKNOWN_OP` fullmatch gives the "unknown operator" message; otherwise "could not parse '<stripped line>'". Error messages carry no `Error:` prefix (the CLI adds it).
- [ ] **Step 4:** `pytest tests/unit/test_parser.py -v` → PASS.
- [ ] **Step 5:** Commit `#3 add expression parser`.

---

### Task 5: Interactive CLI  (PR 3)

**Files:** Create `src/calculator/cli.py`, `src/calculator/__main__.py`, `tests/integration/test_cli.py`; modify `src/calculator/__init__.py` (re-export `calculate`, `Operator`, `parse_expression`, `format_result`, error classes).

**Interfaces:**
- Consumes: `parse_expression`, `calculate`, `format_result`, `CalculatorError`.
- Produces: `run(input_stream: TextIO, output_stream: TextIO) -> int` (returns exit code `0`); `main() -> int` (= `run(sys.stdin, sys.stdout)`); constants `BANNER`, `HELP_TEXT`, `PROMPT = "> "`, `GOODBYE = "Bye!"`.

Exact copy:

```python
BANNER = "Calculator — type an expression like '2 + 3', 'help' for help, 'quit' to exit."
HELP_TEXT = (
    "Enter one operation per line: <number> <op> <number>\n"
    "Operators: + (add), - (subtract), * (multiply), / (divide)\n"
    "Examples: 2 + 3, -1.5 * 4, 10 / 4\n"
    "Commands: help, quit, exit (or Ctrl-D)"
)
```

- [ ] **Step 1: Failing tests** — helper `session(text: str) -> str` runs `run(io.StringIO(text), out)` and returns `out.getvalue()`; assert `run` returns `0` in each case.

```python
def test_happy_path():
    out = session("0.1 + 0.2\n7 / 2\nquit\n")
    assert out == f"{BANNER}\n> 0.3\n> 3.5\n> {GOODBYE}\n"


def test_error_then_continues():
    out = session("10 / 0\n2 $ 3\n2 + 2\nquit\n")
    assert "Error: division by zero\n" in out
    assert "Error: unknown operator '$' (use + - * /)\n" in out
    assert out.endswith("> 4\n> Bye!\n")


def test_help():
    assert HELP_TEXT in session("help\nquit\n")


@pytest.mark.parametrize("cmd", ["quit", "exit", "QUIT", "  exit  "])  # Review Focus 5
def test_quit_variants(cmd):
    assert session(f"{cmd}\n2 + 2\n").endswith(f"> {GOODBYE}\n")


def test_blank_and_whitespace_lines_reprompt():  # Review Focus 5
    assert session("\n   \n2 + 2\nquit\n") == f"{BANNER}\n> > > 4\n> {GOODBYE}\n"


def test_eof_exits_cleanly():
    assert session("2 + 2\n").endswith(f"> 4\n> \n{GOODBYE}\n")


def test_windows_line_endings():  # Review Focus 4
    assert "> 5\n" in session("2 + 3\r\nquit\r\n")


def test_ctrl_c_exits_cleanly():
    class Interrupting(io.StringIO):
        def readline(self, *a):
            raise KeyboardInterrupt

    out = io.StringIO()
    assert run(Interrupting(), out) == 0
    assert out.getvalue().endswith(f"> \n{GOODBYE}\n")


def test_python_dash_m_end_to_end():
    result = subprocess.run(
        [sys.executable, "-m", "calculator"],
        input="6 * 7\nquit\n",
        capture_output=True,
        text=True,
        timeout=10,
        check=True,
    )
    assert "> 42\n" in result.stdout and result.stderr == ""
```

- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement `run`: print banner; loop: write `PROMPT` and flush, `readline()`; `""` (EOF) or `KeyboardInterrupt` → write `"\n"` + `GOODBYE` line, return 0; strip; empty → continue; `lower()` in `{"quit", "exit"}` → `GOODBYE`, return 0; `"help"` → `HELP_TEXT`; else parse → calculate → format and print, catching only `CalculatorError` → `Error: <message>`. `__main__.py`: `raise SystemExit(main())`.
- [ ] **Step 4:** `pytest` (full suite) → PASS, coverage ≥ 90%. Manual check: `python -m calculator`, try `0.1 + 0.2`, `10 / 0`, `abc`, Ctrl-C → no traceback.
- [ ] **Step 5:** Commit `#3 add interactive CLI`, push, open PR 3, verify CI, **stop for review**.

---

### Task 6: Transcript exporter  (PR 4)

**Files:** Create `tools/__init__.py`, `tools/export_transcript.py`, `tests/tools/__init__.py`, `tests/tools/test_export_transcript.py`, `tests/tools/fixtures/session.jsonl` (hand-written, synthetic — no real log data).

Session-log facts (from inspecting a real log): one JSON object per line; only `type` in `{"user","assistant"}` matters. `message.content` is a string or a list of blocks typed `text`, `thinking`, `tool_use`, `tool_result`. `isMeta: true` marks injected context (skill text, reminders). Every entry has `timestamp` (ISO 8601) and `sessionId`. Subagent logs live in `<session-id>/subagents/agent-*.jsonl`.

**Interfaces:**
- Produces: `redact(text: str, *, home: str, emails: Sequence[str]) -> str`; `render_session(lines: Iterable[str]) -> str`; `export(project_dir: Path, output: Path, *, home: str, emails: Sequence[str]) -> None`; CLI `python -m tools.export_transcript --project-dir <dir> --output dist/TRANSCRIPT.txt --email <addr>` (repeatable `--email`; `home` defaults to `Path.home()`).

Render rules *(updated from the real log format)*: `USER:` for user text, `ASSISTANT:` for assistant text, `ASSISTANT (thinking):` for non-empty thinking, one line `[tool call] <name>: <description or first 120 chars of input>` per tool_use, one line `[tool result] <first 200 chars, whitespace collapsed>` per tool_result, `[context] <first 80 chars>` for `isMeta` entries, `SUBAGENT / SESSION MESSAGE:` + full text for `queued_command` attachments in prompt mode (subagent reports), `[background task] <summary>` for task notifications; other attachments/system entries skipped. Each entry prefixed with its timestamp. Malformed or non-object JSON lines → `[unreadable log line]`, never a crash.

Output layout: a header note listing exactly what was redacted and why (spec §9); main sessions (`*.jsonl` directly in `project_dir`) ordered by first timestamp, each under `===== Session <id> (<first timestamp>) =====`; then `===== Appendix: subagent logs =====` with each subagent file rendered under its file name.

- [ ] **Step 1: Failing tests** — `redact` masks the home path (`[REDACTED:home]`), each email (`[REDACTED:email]`), and token shapes `ghp_…`, `github_pat_…`, `sk-ant-…`, `AKIA[0-9A-Z]{16}` (`[REDACTED:secret]`), and leaves normal text unchanged; `render_session` over the fixture yields the expected labels in order, the meta line as `[context]`, and `[unreadable log line]` for a bad line; `export` on a `tmp_path` project with two sessions and one subagent file orders sessions by timestamp, ends with the appendix, starts with the redaction note, and contains no fixture email or home path.
- [ ] **Step 2:** Run `pytest tests/tools -v --no-cov` → FAIL.
- [ ] **Step 3:** Implement per the rules above; redaction is applied once to the fully rendered text.
- [ ] **Step 4:** `pytest tests/tools -v --no-cov` → PASS; `mypy` clean. Run it for real into `dist/TRANSCRIPT.txt`, then `grep -c "<user email>\|/home/ido" dist/TRANSCRIPT.txt` → `0`, and skim the start and end for readability.
- [ ] **Step 5:** Commit `#4 add transcript exporter`.

---

### Task 7: Submission packaging  (PR 4)

**Files:** Create `tools/package_submission.sh`, `tests/tools/test_package_submission.py`.

**Interfaces:**
- Consumes: `tools.export_transcript` CLI.
- Produces: `tools/package_submission.sh --questionnaire <path.pdf> --email <addr>` → `dist/hackeru-calculator-submission.zip`.

Behavior: `set -euo pipefail`; fail if the working tree is dirty or the questionnaire file is missing / not a PDF (`file --mime-type` = `application/pdf`); regenerate `dist/TRANSCRIPT.txt`; stage `git clone --quiet . <tmp>/hackeru-calculator` (keeps full history, drops untracked junk), copy `TRANSCRIPT.txt` and the PDF (as `questionnaire.pdf`) into it, `zip -rq`; fail with a message if the ZIP is over 5 MB (5 242 880 bytes); print the path and size.

- [ ] **Step 1: Failing test** — run the script via `subprocess` against a temp clone of the repo with a tiny fake PDF (`%PDF-1.4` header) and a fake project dir: asserts exit 0, ZIP exists, `zipfile` listing contains `hackeru-calculator/README.md`, `hackeru-calculator/.git/HEAD`, `hackeru-calculator/TRANSCRIPT.txt`, `hackeru-calculator/questionnaire.pdf`; second test: missing PDF → non-zero exit and message on stderr. (Add `--project-dir` override to the script for testing.)
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → PASS; `shellcheck tools/package_submission.sh` clean (add `shellcheck` pre-commit hook).
- [ ] **Step 5:** Commit `#4 add submission packaging script`.

---

### Task 8: README and final verification  (PR 4)

**Files:** Create `README.md`.

- [ ] **Step 1:** Write `README.md` with sections: Overview (task + what was built); Quick start (`python -m venv`, `pip install -e .`, `python -m calculator` / `calc`, sample session from spec §6); Usage (grammar, operators, commands, error examples); Design (layer diagram, Decimal decision, links to spec and ADRs); Testing (`pytest`, coverage, test layout); Tooling (lint, types, pre-commit, CI, security, Dependabot); How AI was used (Claude Code with Opus 5.5; brainstorming → spec → independent builder review → plan → TDD; subagents for page reading and reviews; how outputs were verified — tests, CI, user review of every PR; where things went wrong and were corrected — fill in from the real history); Submission contents (ZIP layout, how the transcript is produced and what is redacted).
- [ ] **Step 2:** Verify every command in the README in a fresh clone: `git clone <repo> /tmp/... && python -m venv .venv && pip install -e ".[dev]" && pytest && python -m calculator <<< $'2 + 3\nquit'` → passes, prints `5`.
- [ ] **Step 3:** `pre-commit run --all-files && pytest && python -m build` → all green.
- [ ] **Step 4:** Commit `#4 add README`, push, open PR 4, verify CI, **stop for review**.
- [ ] **Step 5 (after user merges PR 4, user supplies questionnaire PDF):** `git switch main && git pull && tools/package_submission.sh --questionnaire <pdf> --email <addr>` → ZIP ≤ 5 MB. Unzip into a temp dir and run the README quick start from it. Hand the ZIP path to the user; the user sends the email.

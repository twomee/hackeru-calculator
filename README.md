# hackeru-calculator

An interactive command-line calculator for the four basic operations, with **exact decimal
arithmetic**. It was built for the HackerU premium AI program assessment, and the whole
project, from reading the brief to the final ZIP, was done with an AI coding agent
(Claude Code). [How AI was used](#how-ai-was-used) describes that process, and
`TRANSCRIPT.txt` (in the submission ZIP) is the complete record of it.

```
$ python -m calculator
Calculator — type an expression like '2 + 3', 'help' for help, 'quit' to exit.
> 0.1 + 0.2
0.3
> 9999999999999999999999999999 * 9
89999999999999999999999999991
> 1 / 3
0.3333333333333333333333333333
> 10 / 0
Error: division by zero
> quit
Bye!
```

## Contents

- [Quick start](#quick-start)
- [Usage](#usage)
- [Design](#design)
- [Testing](#testing)
- [Tooling and CI](#tooling-and-ci)
- [How AI was used](#how-ai-was-used)
- [Submission contents](#submission-contents)

## Quick start

Requires Python 3.10 or newer. There are no runtime dependencies.

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e .
python -m calculator        # or simply: calc
```

To work on the code (tests, linters, hooks):

```bash
pip install -e ".[dev]"
pre-commit install
pytest
```

## Usage

Enter **one operation per line**: `<number> <operator> <number>`.

| Operator | Meaning | Example | Result |
|---|---|---|---|
| `+` | add | `2.5 + 0.5` | `3` |
| `-` | subtract | `-2 - -3` | `1` |
| `*` | multiply | `1.5 * 4` | `6` |
| `/` | divide | `10 / 4` | `2.5` |

- **Numbers:** optional sign, ASCII digits, optional decimal part: `3`, `-3`, `2.5`, `.5`.
  Scientific notation (`1e5`), `nan`/`inf`, `1_000` and non-ASCII digits are rejected.
- **Whitespace:** spaces around the operator are optional (`2+3`). Unicode spaces pasted from
  web pages count as spaces, and zero-width characters are ignored.
- **Commands:** `help`, `quit`/`exit` (any letter case), Ctrl-D. Ctrl-C also exits cleanly.
- **Limits:** a line may be up to 1000 characters.

**Results.** `+ - *` are exact, so every digit is kept, however many there are. Division is exact
whenever the answer has a finite decimal form (`1 / 8` → `0.125`). Answers that repeat
forever are rounded to 28 decimal places, so every digit before the point is kept (`10 / 3` →
`3.3333333333333333333333333333`); below 1 they keep 28 significant digits (`1 / 300` →
`0.003333333333333333333333333333`). Results are always printed in plain
notation, never as `1E+30`.

**Errors** are printed, and the session continues. The program never shows a traceback.

```
> 10 / 0          Error: division by zero
> 2 $ 3           Error: unknown operator '$' (use + - * /)
> 2 − 3           Error: unknown operator '−' (use + - * /; did you mean '-'?)
> abc             Error: could not parse 'abc' — expected: <number> <op> <number>
> (1001 chars)    Error: input too long (max 1000 characters)
```

## Design

```
cli.py ──► parser.py ──► core.py ◄── formatting.py
  │            │            │              │
  │            └────────────┴──► errors.py ◄┘
  └─ the only code that touches real stdin/stdout
                        _decimal.py (private: contexts, range checks)
```

| Module | Responsibility | Knows nothing about |
|---|---|---|
| `core.py` | Arithmetic on `Decimal`: `calculate(operator, left, right)` | text, I/O |
| `parser.py` | One line of text → `ParsedExpression(left, operator, right)` | arithmetic, I/O |
| `formatting.py` | `Decimal` → display string (plain notation, no trailing zeros) | parsing, I/O |
| `cli.py` | The REPL loop; `run(input, output)` takes its streams as parameters | arithmetic rules |
| `errors.py` | `CalculatorError` → `ParseError`, `DivisionByZeroError`, `InvalidNumberError`, `ResultOutOfRangeError` | — |
| `_diagnostics.py` (private) | Explains *why* a line didn't parse (look-alike characters such as `−` or `×`, invisible characters shown escaped) | arithmetic, I/O |

Key decisions (full reasoning in [`docs/`](docs/)):

- **`Decimal`, not `float`** ([ADR 0001](docs/adr/0001-decimal-arithmetic.md)). With `float`,
  `0.1 + 0.2` gives `0.30000000000000004`. Every operation runs in its own fresh, fully
  pinned decimal context, so no global setting can change a result.
- **One operation per line** ([ADR 0002](docs/adr/0002-single-operation-repl.md)). The task
  asks for four operations. Operator precedence and parentheses would need a real
  expression parser, and the task doesn't need one. Because the core is independent of the
  UI, a GUI, an API or an expression parser could be added later without changing it.
- **Strict parsing before `Decimal()`.** Python's `Decimal()` accepts `nan`, `1e5`, `1_000` and
  `٣`. The parser validates with ASCII-only patterns first.
- **Errors are typed.** The CLI catches `CalculatorError` only: user mistakes become
  friendly messages, and any other exception is a real bug that must not be hidden.
- **Dependency injection for I/O.** `run(input_stream, output_stream)` lets integration tests
  drive whole sessions with `io.StringIO`. Terminal and pipe quirks (invalid UTF-8,
  `| head`) are handled once, in `main()`.

Design spec: [`docs/superpowers/specs/2026-12-10-calculator-design.md`](docs/superpowers/specs/2026-12-10-calculator-design.md).
Implementation plan: [`docs/superpowers/plans/2026-12-10-calculator.md`](docs/superpowers/plans/2026-12-10-calculator.md).

## Testing

```bash
pytest                  # all tests + coverage report (fails under 90%)
pytest tests/unit --no-cov   # fast unit tests only (a subset can't meet the coverage gate)
```

| Folder | What it covers |
|---|---|
| `tests/unit/` | core arithmetic (exactness, rounding, range edges, error cases), formatting, parser (valid/invalid input tables) |
| `tests/integration/` | whole REPL sessions through `run()`, plus real `python -m calculator` subprocesses (invalid UTF-8, broken pipe, ASCII-only terminal) |
| `tests/tools/` | the transcript exporter and the packaging script |

Coverage is 100% (lines and branches), including code that only runs in subprocesses. Every
feature was written test-first (red → green). Commits contain the test and the code together,
so the red step is visible in `TRANSCRIPT.txt` (the failing run before each fix), and the
commit messages describe the failing case each fix reproduces.

## Tooling and CI

| Concern | Tool | Where |
|---|---|---|
| Lint + format | Ruff (same pinned version in both, checked by a test) | pre-commit, CI |
| Types | mypy `--strict` (source, tools and tests) | CI |
| Tests + coverage gate | pytest, pytest-cov (≥ 90%) | CI on Python 3.10–3.13 |
| Build check | `python -m build`, wheel installed in a clean venv | CI |
| Leaked secrets | Gitleaks (full history) | pre-commit, CI |
| Vulnerable dependencies | Trivy filesystem scan (see the note below) | CI on every PR, `main`, and weekly |
| Shell scripts | shellcheck | pre-commit |
| Dependency updates | Dependabot (pip, GitHub Actions, pre-commit hooks) | weekly |

**About the Trivy scan:** the calculator has no runtime dependencies, and the development
tools in `pyproject.toml` are version ranges, not a lock file, so today Trivy has almost
nothing to check. It is there so that a dependency or lock file added later is scanned from
day one. Dependabot is what keeps the tools themselves up to date.

GitHub Actions are pinned to full commit SHAs, not tags, because a tag can be moved to point
at different code. Work was tracked in GitHub Issues (#1–#4), one branch and PR per issue,
with the issue number at the start of each feature commit message (`#3 add expression parser`).

## How AI was used

**Tool:** Claude Code (desktop app), model Claude Opus 5.5. Everything was done through it:
reading the brief, design, planning, code, tests, reviews, CI, PRs, this README and the
packaging. Two things shaped how it worked:

- **My standing instructions** (a `CLAUDE.md` file Claude Code loads in every session):
  branch and PR per change, tests for everything, CI with lint/tests/build, secret and
  vulnerability scanning, pre-commit hooks, and explaining the *why* behind decisions.
- **Workflow skills** (the open-source Superpowers set): *brainstorming* for the design
  conversation, *writing-plans* for the task plan, and *test-driven-development* for every
  code change.

**Workflow:** I deliberately split the work into gated steps rather than asking for "a
calculator":

1. **Understand the brief.** A subagent (a separate AI agent) read the exam page and reported
   every requirement. I checked its summary before anything else.
2. **Design.** The agent asked one question at a time and offered options with trade-offs:
   CLI vs GUI vs REST API, REPL vs one-shot commands, scope of expressions. I made those
   decisions; the agent recorded its own smaller calls (e.g. `Decimal` over `float`)
   explicitly so I could overrule them.
3. **Independent design check.** A fresh subagent read the written spec *as if it had to build
   from it alone* and listed what was still ambiguous (transcript scope, redaction, repo
   setup, PR flow). Those gaps were closed before planning.
4. **Plan.** A task-by-task plan with exact interfaces, test cases and a "Review Focus" list of
   risky inputs (non-ASCII digits, huge input, very large results).
5. **Test-driven implementation.** For each task: write the test, *watch it fail*, implement,
   watch it pass, commit.
6. **Independent code review.** From PR #7 on, each PR was reviewed by a *fresh* agent with
   no memory of writing the code, so its feedback wasn't biased by the author's assumptions.
   Findings were fixed test-first, then reviewed again by another fresh agent until
   nothing Critical or Important remained, and only then was the PR merged. (PR #5, the
   project scaffolding, was merged by me after CI passed, before this rule existed.)

**Verifying the model's output.** I didn't trust "it works" claims: every change was backed by
a test that was seen failing first, CI on four Python versions, and the independent
reviews. The reviews caught real bugs that the original tests missed, for example:

- `9999999999999999999999999999 * 9` printed `…990` instead of `…991`. A blanket 28-digit
  precision silently changed digits, and the original test only checked that the output
  "looked like" an integer. Fix: `+ - *` became exact, and tests now assert exact values.
- Division rounded answers that have an exact decimal form (`…891 / 2` lost its `.5`).
- Formatting quietly used Python's *global* decimal settings, so other code could change the output.
- Extreme inputs to the core (`1E+999999999999`) could cause `MemoryError` instead of a clean error.
- Invalid UTF-8 input and `| head` printed tracebacks, and the 1000-character limit was really 999.

Each one is described in its PR, with the failing test that reproduced it. The lesson I took:
a test that checks the *shape* of an answer instead of its *value* can pass on a wrong
answer. Asserting exact values matters.

**Where the human stayed in control.** I decided the interface, the scope and the workflow,
including the "fresh reviewer for every PR" rule, which I introduced midway, after the
first PR had been reviewed only by the agent that wrote it. The agent stated each decision it
made on its own, with its reasoning, so I could overrule it; they are all in `TRANSCRIPT.txt`.

## Submission contents

The submission is a single ZIP (≤ 5 MB) built by `tools/package_submission.sh`:

```
hackeru-calculator/
├── src/, tests/, docs/, tools/, README.md, …   the repository
├── .git/                                       full commit history
├── TRANSCRIPT.txt                              every prompt and every model response
└── questionnaire.pdf                           the candidate questionnaire
```

```bash
tools/package_submission.sh --questionnaire questionnaire.pdf --email you@example.com  # --email is repeatable
# needs: a clean checkout of main that matches origin/main, and git, zip, file and gitleaks
```

**The transcript** is generated by `tools/export_transcript.py` from Claude Code's own session
logs: every session for this project, oldest first, followed by the full logs of the
subagents as an appendix. Subagent reports are included in full. Nothing is reworded,
reordered or removed. The only changes, stated at the top of the file:

- **Masked:** my email addresses (the git one, and the Claude account email that Claude Code
  adds to each session, which is found and masked automatically), my home directory path,
  and anything shaped like an API token. The git history in the ZIP still has the commit
  author email, as every public commit on GitHub does.
  The packaging script also scans the finished transcript with Gitleaks and refuses to
  build the ZIP if it finds anything.
- **Shortened:** tool calls and tool results are cut to one line each, and long injected
  context (such as skill instructions) to its first 80 characters. My answers to the
  agent's questions, the end-of-turn questions and buttons I replied to, and subagent
  reports are always kept in full.
- **Labeled:** text Claude Code generated by itself (a summary written when a conversation
  got too long, background-task notices) is labeled as such, never as `USER`.

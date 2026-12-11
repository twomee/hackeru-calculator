# Calculator — Design

Date: 2026-12-10
Status: Approved by user 2026-12-10

## 1. Intent and the why

This is the entry assessment for the HackerU premium AI program for experienced developers
(source: https://ai-course-premium-exam.vercel.app/). The task is a calculator that does the
four basic operations and has a test suite. **The whole process must be done with AI tools and
documented.** Graders score:

| Criterion | What they look for |
|---|---|
| Code & tests | A working solution that meets the requirements |
| AI usage | Clear prompts, iteration on feedback, verification of model output |
| Transcript | A complete, faithful record of the process, start to finish |
| README | Complete, organized docs that let someone understand and run the project |
| Submission | One ZIP, ≤ 5 MB |

So the product is two things at once: a small, clean, well-tested calculator, and a visible,
disciplined AI-assisted engineering process (design → plan → TDD implementation → review →
verification).

## 2. Goals, non-goals, anti-goals

**Goals**
- Add, subtract, multiply, divide — exact decimal results.
- Interactive CLI (REPL), one binary operation per line: `a op b`.
- Clear, friendly errors for bad input and division by zero; the REPL never crashes.
- Thorough tests (unit for core + parser, integration for the REPL loop), coverage enforced.
- Professional tooling: lint/format, CI, secret scanning, dependency updates, pre-commit.
- Submission package: README, transcript text file, questionnaire PDF, all in one ZIP ≤ 5 MB.

**Non-goals**
- Chained expressions or operator precedence (`2 + 3 * 4`), parentheses.
- Extra operations (power, sqrt, %), memory keys, history.
- GUI, web UI, REST API (the core is UI-agnostic so these could be added later).
- Packaging to PyPI, Docker, deployment.

**Anti-goals** (would be a failure even if it "works")
- A traceback ever shown to the user in the CLI.
- `0.1 + 0.2` printing `0.30000000000000004`.
- Business logic living inside the CLI layer.
- A transcript that's incomplete or edited to look better than the real process.
- Over-engineering that buries a 4-operation calculator under layers that a grader has to dig through.

## 3. Constraints

- Language: Python (user's choice). Target **Python ≥ 3.10** (local interpreter is 3.10.12).
- No runtime dependencies — stdlib only. Dev dependencies only for tooling.
- Final ZIP ≤ 5 MB.
- Work on branches, never directly on `main`; changes land via PR with CI passing (user standard).

## 4. Approaches considered

**Interface** (decided by user: A)
- **A. Core engine + CLI REPL** — chosen. Smallest surface, easiest to test thoroughly, clean layering.
- B. Engine + Tkinter GUI — nicer to look at, but GUI testing is awkward and adds an event layer.
- C. Engine + REST API (FastAPI) — shows backend skills but heavy structure for four operations.

**CLI style** (decided by user: 1)
- **1. Interactive REPL, `a op b` per line** — chosen. Feels like a calculator; needs a tiny parser.
- 2. One-shot subcommands (`calc add 2 3`) — most scriptable, least calculator-like.
- 3. Both — best UX, more code.

**Expression scope** (decided by user): single binary operation per line. A precedence-aware
parser was rejected as scope the task doesn't ask for.

**Number type** (my call): `decimal.Decimal` over `float`, so results are exact for decimal
input (`0.1 + 0.2 == 0.3`). `fractions.Fraction` was rejected — `1 / 3` would print as `1/3`,
which is surprising in a calculator.

## 5. Architecture

Three layers, dependencies point inward only (CLI → parser → core):

```
src/calculator/
├── __init__.py       # public API re-exports
├── __main__.py       # `python -m calculator` → cli.main()
├── core.py           # pure arithmetic: add, subtract, multiply, divide, calculate(op, a, b)
├── parser.py         # text "a op b" → ParsedExpression(left: Decimal, op: Operator, right: Decimal)
├── formatting.py     # Decimal → display string
├── errors.py         # CalculatorError hierarchy
└── cli.py            # REPL loop; I/O injected for testability
tests/
├── unit/  test_core.py, test_parser.py, test_formatting.py
└── integration/  test_cli.py   # drives the REPL with fake input/output streams
```

**Responsibilities**
- `core` — knows nothing about strings or I/O. Takes `Decimal`s, returns `Decimal`. Raises
  `DivisionByZeroError`. `Operator` is an `Enum` (`+ - * /`) mapped to functions in a dict, so
  adding an operation later is one entry plus a test (open/closed).
- `parser` — validates and tokenizes a single line. Raises `ParseError` with a human-readable
  message describing what was wrong.
- `formatting` — turns results into clean strings (see §6).
- `cli` — reads a line, handles commands (`quit`/`exit`/`help`), calls parser → core →
  formatter, prints the result or the error message. `run(input_stream, output_stream)` takes
  its streams as parameters (dependency injection) so integration tests need no subprocess or
  monkeypatching. `main()` wires real stdin/stdout.

**Error hierarchy**
```
CalculatorError
├── ParseError              # malformed input, unknown operator, invalid number
├── DivisionByZeroError
├── InvalidNumberError      # NaN / Infinity / out-of-range number (PR #7 review)
└── ResultOutOfRangeError   # result too large or too small for the range (PR #7 review)
```
The CLI catches `CalculatorError` only. Anything else is a real bug and is allowed to surface
(we don't silently swallow unexpected failures).

## 6. Behavior spec

**Input grammar** (whitespace around the operator optional):
```
line   := number ws? op ws? number
number := optional sign, digits, optional decimal part   e.g. 3, -3, 2.5, -0.75, .5
op     := + | - | * | /
```
Examples that must parse: `2+3`, `2 + 3`, `-2 - -3`, `2.5 * 4`, `  10 / 4  `, `.5+.5`.
Examples that must be rejected with a clear message: empty line (ignored, just reprompt),
`abc`, `2 +`, `+ 3`, `2 $ 3`, `2 + 3 + 4`, `1e5 + 1` (scientific notation not supported),
`nan + 1`, `inf * 2`.

**Input handling** *(added after PR #8 review)*:
- The 1000-character limit applies to the line without its line ending (`\n` or `\r\n`).
  Longer lines are read in bounded chunks and rejected, never held in memory whole.
- Whitespace that is drawn blank (tabs, non-breaking and other Unicode spaces) counts as a
  space. This is an explicit list, not Python's `isspace()`: U+1680 OGHAM SPACE MARK is
  "whitespace" but drawn as a dash, so it is rejected (and shown escaped). A short allowlist of invisible characters that can't change meaning (zero-width
  space/joiners, word joiner, BOM) is ignored. The list is judged by how a terminal draws
  each character (display width 0); the soft hyphen is *not* on it, because terminals show
  it as `-` (`5<soft hyphen>-3` looks like `5--3`). Every other invisible character
  (invisible plus/times, bidi overrides as in "Trojan Source") is rejected and shown
  escaped, because silently deleting it could change the answer. Digits stay ASCII-only
  for the same reason. Commands and blank lines use exactly the same cleanup.
- Input echoed in error messages has control characters escaped (`\x1b`), so pasted
  terminal escape sequences are shown, not executed.
- Look-alike operators get a hint: `2 − 3` → `unknown operator '−' (use + - * /; did you
  mean '-'?)` (also dashes and hyphens, `×`, `x`, `÷`, `∕`, `∗`, full-width `＋－＊／`; `·` suggests `'*' or '.'`). A look-alike
  inside a number (`−5 + 1`) adds `(did you mean '-' instead of '−'?)` to "could not parse".
- Closed, unreadable or unwritable stdin/stdout ends with one `error: …` line on stderr
  and exit code 1, never a traceback.
  A closed output pipe exits quietly with 141 even if it closes right before `Bye!`; a
  second Ctrl-C exits with 130. On a terminal, Ctrl-D pressed twice mid-line starts a new
  line before the result.
- Invisible-but-printable characters (combining marks, variation selectors, Hangul filler)
  are escaped in error messages too, so an error never shows a line that looks valid.
- Scientific notation gets an explicit note: `2e3 + 1` → `could not parse … (scientific
  notation (like 1e5) is not supported)`.
- Invalid UTF-8 input becomes a "could not parse" error. If the output pipe closes
  (`| head`), the program exits quietly with code 141. Neither prints a traceback.

**Commands:** `quit`, `exit` (case-insensitive), and EOF (Ctrl-D) end the session cleanly.
Ctrl-C ends the session cleanly too (no traceback). `help` prints usage.

**Output formatting:**
- Integral results print without decimals: `2 + 3` → `5`, `2.5 * 2` → `5`.
- Non-integral results print in plain notation with trailing zeros stripped: `10 / 4` → `2.5`.
- `+`, `-` and `*` are exact, with every digit kept however long the result is:
  `9999999999999999999999999999 * 9` → `89999999999999999999999999991`. *(Clarified after PR #7
  review: a fixed 28-digit precision for every operation silently changed digits.)*
- Division is exact whenever the quotient has a finite decimal form
  (`123456789012345678901234567891 / 2` → `61728394506172839450617283945.5`). Only repeating
  decimals are rounded, to 28 significant digits (Python's default precision):
  `1 / 3` → `0.3333333333333333333333333333`. *(PR #7 review.)* *(Superseded by PR #11: from 1 up, repeating
  quotients keep every integer digit plus 28 decimals, and a terminating quotient is exact
  up to the range, with digits below 1E-999999 rounded off as for `+ - *`. See ADR 0001.)*
- The calculator's range is `1E-999999` to `1E+999999` (Python's default exponent limits).
  Only significant digits count: trailing zeros are ignored and zero is always in range.
  Operands outside it are rejected. A result above it raises "result is too large" instead of
  becoming `Infinity`. A result with digits below `1E-999999` is rounded (half-even) to that
  last digit, and a non-zero result that rounds to `0` raises "result is too small".
- No scientific notation in output for results within normal range.
- `-0` is normalized to `0`.

**Errors (examples):**
```
> 10 / 0
Error: division by zero
> 2 $ 3
Error: unknown operator '$' (use + - * /)
> abc
Error: could not parse 'abc' — expected: <number> <op> <number>
```

**Session sketch:**
```
$ python -m calculator
Calculator — type an expression like '2 + 3', 'help' for help, 'quit' to exit.
> 0.1 + 0.2
0.3
> 7 / 2
3.5
> quit
Bye!
```

## 7. Testing strategy

- **Unit — core:** each operation with positives, negatives, zero, decimals; division by zero
  raises; `0.1 + 0.2 == Decimal("0.3")`; large numbers.
- **Unit — parser:** table-driven (`pytest.mark.parametrize`) valid/invalid cases from §6.
- **Unit — formatting:** integral, fractional, trailing-zero stripping, `-0`, repeating decimal.
- **Integration — CLI:** feed scripted input via `io.StringIO`, assert on output: happy path,
  error lines followed by continued operation, `help`, `quit`, EOF, Ctrl-C.
- Written test-first (TDD), so the transcript shows red → green → refactor.
- Coverage via `pytest-cov`; CI fails under **90%** (a small, pure codebase should clear this
  easily; the user default of 50% is too loose to be meaningful here).

## 8. Tooling (user's dev-platform standards, sized for this project)

| Category | Choice |
|---|---|
| Project config | `pyproject.toml` (PEP 621), `src/` layout |
| Lint + format | Ruff (lint + `ruff format`) |
| Tests + coverage | pytest + pytest-cov, threshold 90% |
| Type checking | mypy (strict) — cheap on a codebase this size, catches real bugs |
| CI | GitHub Actions: lint, type check, tests + coverage, build check (`python -m build`); matrix Python 3.10–3.13 |
| Secret scanning | Gitleaks in pre-commit and in CI |
| Dependency vulns | Trivy filesystem scan in CI, on PRs + weekly schedule |
| Dependency updates | Dependabot (pip + github-actions) |
| Pre-commit | ruff, ruff-format, gitleaks, basic hygiene hooks — must stay < 10 s |
| Task tracking | GitHub Issues on the repo; branch names and commits reference issue IDs (e.g. `#3`) |
| Docs | README (required by exam) + this spec + an ADR folder (`docs/adr/`) for key decisions (Decimal, REPL scope) |
| Docker | Not used — nothing is deployed |
| Secrets / `.env` | Not applicable — the app has no configuration or secrets; no `.env.example` needed |

## 9. Submission package

- `README.md` — what was built, design summary, how to install/run/test, how AI was used
  (tools: Claude Code with Opus; skills, subagents, the design→plan→TDD workflow; how outputs
  were verified), decisions and their reasons.
- `TRANSCRIPT.txt` — produced by a small script (`tools/export_transcript.py`) that converts the
  Claude Code session logs (JSONL in `~/.claude/projects/<this-project>/`) into a readable text
  file of every user prompt and model response, in order. The script itself is part of the
  repo so the process is reproducible and auditable. It is dev tooling, not product code.
  - *Scope (my call):* every main session recorded for this project directory, starting with
    this brainstorming session, merged chronologically with a header per session. Subagent work
    appears as it does in the main log — the prompt sent and the report returned — and the
    full subagent logs (separate JSONL files) are appended as a clearly labelled appendix.
  - *End point (my call):* the transcript is regenerated as the last step of packaging, so it
    runs up to the packaging command itself.
  - *Redaction (my call):* content is not edited, reworded or reordered. The only change is
    mechanical masking of secrets (tokens/keys by pattern) and the user's email address and home
    directory path, each replaced by a `[REDACTED:<kind>]` marker. A note at the top of the
    file says exactly what is masked and why.
  - *Not committed (my call):* `TRANSCRIPT.txt` is generated at packaging time into `dist/` and
    goes into the ZIP only. It's gitignored, so it never enters history and Gitleaks never
    has to allow-list it.
- `questionnaire.pdf` — filled in and saved by the user from the exam page (user action).
- `tools/package_submission.sh` — builds the ZIP from the repository **including its git
  history** (my call: the commit trail is the strongest evidence of the TDD and branch/PR
  process, and it fits easily under 5 MB), plus the transcript and PDF, then fails if the ZIP
  is over 5 MB.

**Work breakdown (my call):** about four PRs, each with a GitHub issue: (1) project scaffold +
tooling + CI, (2) core + formatting, (3) parser + CLI, (4) README, transcript export, packaging.
Small enough to review, few enough that the transcript stays readable.

**Repository and review (decided by user):** a new **public** GitHub repo,
`twomee/hackeru-calculator`. Claude opens each PR and stops; **the user reviews and merges**.
No PR is merged by Claude.

## 10. What's left to the builder

- Exact wording of help text and error messages (following the examples in §6).
- Internal helper names and file splits within the layers above.
- CI workflow file layout (single vs multiple workflow files).
- Transcript script output format details (as long as it's chronological, complete, and
  readable, with clear "USER:" / "ASSISTANT:" markers; tool calls summarized in one line each).

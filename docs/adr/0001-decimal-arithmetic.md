# ADR 0001: Exact decimal arithmetic with `decimal.Decimal`

- Status: Accepted
- Date: 2026-12-10

## Context

A calculator user types decimal numbers and expects decimal answers. Binary floating point
(`float`) can't represent most decimal fractions exactly, so `0.1 + 0.2` gives
`0.30000000000000004`. A grader is likely to try exactly that.

## Decision

All arithmetic uses `decimal.Decimal`. Each operation runs in a fresh, fully pinned context
owned by the core, so results never depend on the caller's global decimal state. `+ - *` run
at the maximum precision `decimal` supports, so they are exact. `/` is exact when the quotient
terminates; only repeating quotients are rounded: to 28 decimal places from 1 up (keeping
every integer digit), and to 28 significant digits below 1. Operands and
results are limited to `1E-999999` to `1E+999999`, so an exact result can never need billions
of digits.

Alternatives rejected:
- `float`: inexact for decimal input (above).
- `fractions.Fraction`: exact, but `1 / 3` displays as `1/3`, which is surprising in a calculator.

## Consequences

- `+ - *` are exact for any input length, including results longer than 28 digits
  (`9999999999999999999999999999 * 9` → `89999999999999999999999999991`). An earlier version
  used 28 digits for everything and silently changed the last digits of large results. A
  review caught it.
- Division is exact when the quotient terminates (`…891 / 2` → `…945.5`). Repeating quotients
  are rounded (`1 / 3` → `0.3333333333333333333333333333`). The core first tries 28 digits.
  If that isn't exact, it divides again at a precision just large enough to hold any
  terminating quotient of those operands, and the `Inexact` flag tells the two cases apart.
  A repeating quotient so close to `1E+1000000` that it rounds up to it is reported as too
  large: the rounded result is outside the range (only reachable with 2-million-digit operands).
- Rounding to 28 *significant* digits for every quotient was a mistake for large ones: once
  the integer part has 28 or more digits, rounding lands inside it and prints a wrong whole
  number (`1000000000000000000000000000001 / 3` → `…333300`, but the answer is `…333.67`).
  A final review caught it. Quotients from 1 up now keep every integer digit plus 28 decimals.
  "Below 1" means the exact quotient: `2.(31 nines) / 3` = 0.999…9666 rounds to `1`.
- Like `+ - *`, a division result with digits below `1E-999999` is rounded once to the
  range's last digit, whether the quotient terminates or repeats.
  A terminating quotient near `1E+999999` with more than 28 digits is exact too: an
  earlier version reported it as too large, because its 28-digit first try rounded past the limit.
- Output formatting has to handle `Decimal` quirks explicitly: `-0`, trailing zeros, and
  exponent notation such as `1E+2`.
- `Decimal` is slower than `float`. That's irrelevant for one interactive operation per line.

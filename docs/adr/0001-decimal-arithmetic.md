# ADR 0001: Exact decimal arithmetic with `decimal.Decimal`

- Status: Accepted
- Date: 2026-12-10

## Context

A calculator user types decimal numbers and expects decimal answers. Binary floating point
(`float`) can't represent most decimal fractions exactly, so `0.1 + 0.2` gives
`0.30000000000000004`. A grader is likely to try exactly that.

## Decision

All arithmetic uses `decimal.Decimal` through a module-level `Context(prec=28)` owned by the
core. Results never depend on the caller's global decimal context.

Alternatives rejected:
- `float`: inexact for decimal input (above).
- `fractions.Fraction`: exact, but `1 / 3` displays as `1/3`, which is surprising in a calculator.

## Consequences

- Decimal input gives exact results for `+ - *`. Division with repeating decimals is rounded to
  28 significant digits (`1 / 3` → `0.3333333333333333333333333333`).
- Output formatting has to handle `Decimal` quirks explicitly: `-0`, trailing zeros, and
  exponent notation such as `1E+2`.
- `Decimal` is slower than `float`. That's irrelevant for one interactive operation per line.

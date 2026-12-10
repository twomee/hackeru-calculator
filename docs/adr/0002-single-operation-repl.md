# ADR 0002: Interactive REPL with one binary operation per line

- Status: Accepted
- Date: 2026-12-10

## Context

The task requires the four basic operations. Possible interfaces were a GUI, a REST API,
one-shot subcommands, or an interactive REPL. Possible input scopes were single operations or
full expressions with precedence and parentheses.

## Decision

An interactive REPL (`python -m calculator`) that accepts exactly one `<number> <op> <number>`
per line, with `help`, `quit`/`exit`, EOF and Ctrl-C handled.

## Consequences

- A small regex-based parser is enough. No tokenizer, grammar or precedence handling.
- `2 + 3 * 4` is rejected with a clear message instead of being evaluated.
- The core takes `Decimal`s and an `Operator` and knows nothing about text or I/O. A GUI, API
  or expression parser can be added later without changing it.

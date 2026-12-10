"""Error messages for input the parser rejects. Private to the package.

Kept apart from ``parser`` so the grammar stays short: everything here only *explains*
a failure (what the user typed, and what they probably meant); none of it decides
whether input is valid.
"""

import re
import unicodedata

# Characters people type or paste instead of an ASCII operator, with what they probably
# meant. The middle dot is ambiguous: multiplication, or a decimal point (2·5 = 2.5).
_OPERATOR_LOOK_ALIKES: dict[str, tuple[str, ...]] = {
    "−": ("-",),  # minus sign
    "–": ("-",),  # en dash
    "—": ("-",),  # em dash
    "‐": ("-",),  # hyphen
    "‑": ("-",),  # non-breaking hyphen
    "‒": ("-",),  # figure dash
    "﹣": ("-",),  # small hyphen-minus
    "－": ("-",),  # full-width hyphen-minus
    "＋": ("+",),  # full-width plus
    "×": ("*",),  # multiplication sign
    "x": ("*",),
    "X": ("*",),
    "∗": ("*",),  # asterisk operator
    "·": ("*", "."),  # middle dot
    "＊": ("*",),  # full-width asterisk
    "÷": ("/",),  # division sign
    "∕": ("/",),  # division slash
    "／": ("/",),  # full-width solidus
}

# Characters Python calls printable that still show as nothing (or blank) on screen.
_BLANK_LOOKING = frozenset({"ㅤ", "ᅟ", "ᅠ", "ﾠ", "⠀"})
_INVISIBLE_CATEGORIES = frozenset({"Mn", "Me", "Cf"})  # combining marks, format chars
_SCIENTIFIC_NOTATION = re.compile(r"[0-9.][eE][+-]?[0-9]", re.ASCII)
_EXPECTED = "expected: <number> <op> <number>"


def _is_hidden(ch: str) -> bool:
    """True for characters that would be invisible, or act on the terminal, if echoed."""
    if not ch.isprintable():
        return True
    return not ch.isascii() and (
        unicodedata.category(ch) in _INVISIBLE_CATEGORIES
        or ch in _BLANK_LOOKING
        or ch.isspace()  # e.g. U+1680, which survives cleaning because it isn't blank
    )


def for_display(text: str) -> str:
    """Escape hidden characters so the user sees exactly what was typed, and echoed
    input can't drive the terminal (e.g. an ANSI escape sequence)."""
    return "".join(
        ch.encode("unicode_escape").decode("ascii") if _is_hidden(ch) else ch for ch in text
    )


def _suggestion(options: tuple[str, ...]) -> str:
    return " or ".join(f"'{option}'" for option in options)


def failure_message(text: str, unknown_operator: str | None) -> str:
    """Explain why ``text`` didn't parse. ``unknown_operator`` is set when ``text`` looked
    like two numbers around something that isn't one of ``+ - * /``."""
    if _SCIENTIFIC_NOTATION.search(text):  # "2e3" also looks like 2 <op "e"> 3
        return _could_not_parse(text) + " (scientific notation (like 1e5) is not supported)"
    if unknown_operator is not None:
        return _unknown_operator(unknown_operator)
    return _could_not_parse(text)


def _unknown_operator(op: str) -> str:
    """``unknown operator '<op>' (use + - * /)``, plus a hint for a look-alike."""
    meanings = {_OPERATOR_LOOK_ALIKES.get(ch) for ch in op}
    options = meanings.pop() if len(meanings) == 1 else None  # e.g. one or two U+2212
    hint = f"; did you mean {_suggestion(options)}?" if options else ""
    return f"unknown operator '{for_display(op)}' (use + - * /{hint})"


def _could_not_parse(text: str) -> str:
    """``could not parse '<text>' — expected: ...``, plus a look-alike hint if any."""
    message = f"could not parse '{for_display(text)}' — {_EXPECTED}"
    look_alike = next((ch for ch in text if ch in _OPERATOR_LOOK_ALIKES and ch not in "xX"), None)
    if look_alike is not None:
        options = _OPERATOR_LOOK_ALIKES[look_alike]
        message += f" (did you mean {_suggestion(options)} instead of '{look_alike}'?)"
    return message

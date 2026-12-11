"""Export the Claude Code session logs for this project as one readable transcript.

Claude Code stores each session as JSON Lines in ``~/.claude/projects/<project>/``:
one JSON object per line. Subagent runs are stored separately in
``<session-id>/subagents/agent-*.jsonl``. This script renders all of them, oldest
session first, with subagent logs as an appendix.

Nothing is reworded, reordered or removed. The only changes are listed in the note
at the top of the output: masking personal data and secret-shaped strings, and
summarizing tool calls, tool results and injected context to one line each.

Usage::

    python -m tools.export_transcript --project-dir ~/.claude/projects/<project> \\
        --output dist/TRANSCRIPT.txt --email you@example.com
"""

import argparse
import json
import re
from collections.abc import Callable, Iterable, Sequence
from datetime import datetime, timezone
from functools import partial
from pathlib import Path
from typing import Any

TOOL_RESULT_CHARS = 200
TOOL_INPUT_CHARS = 120
CONTEXT_CHARS = 80

_SECRET_PATTERNS = [
    re.compile(r"gh[pousr]_[A-Za-z0-9]{36}"),  # GitHub tokens
    re.compile(r"github_pat_[A-Za-z0-9_]{22,}"),  # GitHub fine-grained tokens
    re.compile(r"sk-ant-[A-Za-z0-9_\-]{20,}"),  # Anthropic API keys
    re.compile(r"AKIA[0-9A-Z]{16}"),  # AWS access key IDs
]

# Deliberately loose: it only extracts addresses from a field known to contain one.
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")

_NOTE = """\
TRANSCRIPT: HackerU calculator exam, built with Claude Code
Generated {generated} by tools/export_transcript.py from the raw Claude Code session logs.

Contents: every session recorded for this project, oldest first, followed by the full
logs of subagents (separate AI agents the main session delegated work to) as an appendix.

Labels: USER is the human author (USER (answer) is the author's choice in a question the
agent asked). ASSISTANT is the main AI agent; "end-of-turn box" is the recap, question and
buttons the app showed the author. MAIN AGENT -> SUBAGENT is a prompt the main agent wrote
for a subagent. SUBAGENT REPORT is a subagent's final report, in full. CONTEXT SUMMARY is
a summary Claude Code wrote itself when a conversation got too long, not the author's words.

Nothing is reworded, reordered or removed, except:
- Masked: [REDACTED:email] (the author's email addresses), [REDACTED:home] (the author's
  home directory path), [REDACTED:secret] (anything shaped like an API token).
- Summarized: each tool call and tool result is one line (results cut to
  {result_chars} characters); injected context such as skill instructions and system
  reminders is cut to {context_chars} characters; empty thinking placeholders are omitted;
  images are shown as [image omitted].
- Left out: Claude Code's internal bookkeeping entries (file-change notices, hook output,
  session metadata). The author's answers to a question appear as USER (answer) instead
  of the raw tool result. A log line that isn't valid JSON appears as [unreadable log line].
- Other markers: [context] injected context, [background task] a task notice, SUBAGENT /
  SESSION MESSAGE a message delivered from another agent while the main agent worked.
"""


def redact(text: str, *, home: str, emails: Sequence[str]) -> str:
    """Mask the home directory path (also in Claude's dashed form), emails and secrets."""
    # The path itself, and Claude Code's log-folder form of it (every character that isn't
    # a letter or digit becomes "-").
    for form in (home, re.sub(r"[^A-Za-z0-9]", "-", home)):
        # Everywhere, even inside a longer name: masking "/home/janet" too is harmless,
        # while leaving the prefix of "/home/janex" visible would leak the real path.
        text = text.replace(form, "[REDACTED:home]")
    for email in emails:
        text = re.sub(re.escape(email), "[REDACTED:email]", text, flags=re.IGNORECASE)
    for pattern in _SECRET_PATTERNS:
        text = pattern.sub("[REDACTED:secret]", text)
    return text


def _one_line(text: str, limit: int) -> str:
    collapsed = " ".join(text.split())
    return collapsed if len(collapsed) <= limit else collapsed[:limit] + "…"


def _timestamp(entry: dict[str, Any]) -> str:
    raw = entry.get("timestamp")
    try:
        moment = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        return "unknown time"
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def _str(value: Any) -> str:
    """A log field as text: ``None`` (or a missing field) becomes ``""``."""
    return "" if value is None else str(value)


def _text_of(content: Any) -> str:
    """Text of a message/tool-result ``content``: a string or a list of blocks."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(_str(block.get("text")) for block in content if isinstance(block, dict))
    return ""


def _peer_report(entry: dict[str, Any]) -> str | None:
    """A background subagent's report, delivered to the main session as a message."""
    origin = entry.get("origin")
    if not isinstance(origin, dict) or origin.get("kind") != "peer":
        return None
    message = entry.get("message")
    fallback = _text_of(message.get("content")) if isinstance(message, dict) else ""
    report = origin.get("handbackReportText") or origin.get("body") or fallback
    return f"SUBAGENT REPORT ({origin.get('name', 'subagent')}):\n{report}"


def _background_task(text: str) -> str:
    summary = re.search(r"<summary>(.*?)</summary>", text, flags=re.DOTALL)
    return f"[background task] {_one_line(summary.group(1) if summary else text, CONTEXT_CHARS)}"


def _input_of(block: dict[str, Any]) -> dict[str, Any]:
    tool_input = block.get("input")
    return tool_input if isinstance(tool_input, dict) else {}


def _dicts(value: Any) -> list[dict[str, Any]]:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _render_question(tool_input: dict[str, Any]) -> str:
    """An AskUserQuestion call: every question and option, in full."""
    lines: list[str] = []
    for question in _dicts(tool_input.get("questions")):
        lines.append(_str(question.get("question")))
        lines.extend(
            f"- {_str(option.get('label'))}: {_str(option.get('description'))}"
            for option in _dicts(question.get("options"))
        )
    return "ASSISTANT (question for the user):\n" + "\n".join(lines)


def _render_end_of_turn(tool_input: dict[str, Any]) -> str:
    """The app's end-of-turn box: the recap, and the question and buttons the user saw."""
    text = f"ASSISTANT (end-of-turn box):\n{_str(tool_input.get('recap'))}"
    if tool_input.get("ask"):
        text += f"\nQuestion: {_str(tool_input['ask'])}"
    buttons = [_str(a.get("label") or a.get("action")) for a in _dicts(tool_input.get("actions"))]
    if buttons:
        text += f"\nButtons: {' | '.join(buttons)}"
    return text


def _render_tool_use(block: dict[str, Any]) -> str:
    name, tool_input = _str(block.get("name")) or "?", _input_of(block)
    if name == "SubagentHandback":
        return f"SUBAGENT REPORT:\n{_str(tool_input.get('message'))}"
    if name == "AskUserQuestion":
        return _render_question(tool_input)
    if name == "mcp__ccd_turn__wrap_up":
        return _render_end_of_turn(tool_input)
    summary = tool_input.get("description") or _one_line(
        json.dumps(tool_input, ensure_ascii=False), TOOL_INPUT_CHARS
    )
    return f"[tool call] {name}: {summary}"


def _answers(entry: dict[str, Any]) -> str | None:
    """The human's answers to an AskUserQuestion call, if this entry carries them."""
    result = entry.get("toolUseResult")
    answers = result.get("answers") if isinstance(result, dict) else None
    if not isinstance(answers, dict):
        return None
    pairs = (f"{question}\n-> {answer}" for question, answer in answers.items())
    return "USER (answer):\n" + "\n".join(pairs)


def _special_user_entry(entry: dict[str, Any]) -> str | None:
    """User-role entries that were not typed by the human (or are answers to a question)."""
    if (report := _peer_report(entry)) is not None:
        return report
    message = entry.get("message")
    text = _text_of(message.get("content")) if isinstance(message, dict) else ""
    if entry.get("isCompactSummary"):
        return f"CONTEXT SUMMARY (auto-generated by Claude Code):\n{text}"
    origin = entry.get("origin")
    if isinstance(origin, dict) and origin.get("kind") == "task-notification":
        return _background_task(text)
    return _answers(entry)


def _render_blocks(entry: dict[str, Any], user_label: str) -> list[str]:
    """Render one user/assistant entry as zero or more transcript items."""
    is_user = entry["type"] == "user"
    if is_user and (special := _special_user_entry(entry)) is not None:
        return [special]
    message = entry.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    blocks = [{"type": "text", "text": content}] if isinstance(content, str) else _dicts(content)
    items: list[str] = []
    for block in blocks:
        kind = block.get("type")
        text = _str(block.get("text"))
        if kind == "text" and is_user and entry.get("isMeta"):
            items.append(f"[context] {_one_line(text, CONTEXT_CHARS)}")
        elif kind == "text":
            items.append(f"{user_label if is_user else 'ASSISTANT'}:\n{text}")
        elif kind == "thinking" and _str(block.get("thinking")).strip():
            items.append(f"ASSISTANT (thinking):\n{block['thinking']}")
        elif kind == "tool_use":
            items.append(_render_tool_use(block))
        elif kind == "tool_result":
            result = _one_line(_text_of(block.get("content")), TOOL_RESULT_CHARS)
            items.append(f"[tool result] {result}")
        elif kind in ("image", "document"):
            items.append(f"[{kind} omitted]")
    return items


def _render_attachment(entry: dict[str, Any]) -> list[str]:
    """Messages delivered while the model was working: subagent reports, task events."""
    attachment = entry.get("attachment")
    if not isinstance(attachment, dict) or attachment.get("type") != "queued_command":
        return []
    prompt = _str(attachment.get("prompt"))
    if attachment.get("commandMode") == "task-notification":
        return [_background_task(prompt)]
    return [f"SUBAGENT / SESSION MESSAGE:\n{prompt}"]


def render_session(
    lines: Iterable[str],
    *,
    user_label: str = "USER",
    clean: Callable[[str], str] = str,
) -> str:
    """Render the JSON lines of one session log as readable text, in log order.

    ``clean`` (e.g. redaction) is applied to each raw line *before* anything is
    shortened, so a secret can't survive by being cut in half. ``user_label`` names
    whoever wrote the "user" turns (the human, or the main agent in a subagent log).
    """
    items: list[str] = []
    for raw_line in lines:
        line = clean(raw_line)
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            entry = None
        if not isinstance(entry, dict):  # broken line, or valid JSON that isn't an entry
            items.append("[unreadable log line]")
            continue
        if entry.get("type") in ("user", "assistant"):
            rendered = _render_blocks(entry, user_label)
        elif entry.get("type") == "attachment":
            rendered = _render_attachment(entry)
        else:
            continue
        items.extend(f"[{_timestamp(entry)}] {item}" for item in rendered)
    return "\n\n".join(items)


def _log_lines(path: Path) -> list[str]:
    """JSON Lines are separated by "\\n" only. (str.splitlines() would also split on
    U+2028, U+0085 and others, which JSON allows unescaped inside strings.)"""
    return path.read_text(encoding="utf-8").split("\n")


def _first_timestamp(path: Path) -> str:
    for line in _log_lines(path):
        try:
            timestamp = json.loads(line).get("timestamp")
        except (json.JSONDecodeError, AttributeError):
            continue
        if isinstance(timestamp, str):
            return timestamp
    return ""


def _by_start_time(paths: Iterable[Path]) -> list[Path]:
    return sorted(paths, key=lambda path: (_first_timestamp(path), path.name))


def account_emails(logs: Iterable[Path]) -> set[str]:
    """Email addresses Claude Code injected into the sessions (``session_context``).

    The account email can differ from the git email, and auto-generated summaries may
    quote it, so it is masked along with the addresses given on the command line.
    """
    found: set[str] = set()
    for log in logs:
        for line in _log_lines(log):
            if '"session_context"' not in line:
                continue
            try:
                attachment = json.loads(line).get("attachment")
                email = attachment["context"]["userEmail"]
            except (json.JSONDecodeError, AttributeError, KeyError, TypeError):
                continue
            if isinstance(email, str):  # "<address>. Use this email address only to ..."
                found.update(_EMAIL.findall(email))
    return found


def export(project_dir: Path, output: Path, *, home: str, emails: Sequence[str]) -> None:
    """Write the full, redacted transcript of every session in ``project_dir``."""
    sessions = _by_start_time(project_dir.glob("*.jsonl"))
    if not sessions:
        raise FileNotFoundError(f"no session logs (*.jsonl) in {project_dir}")
    home = home.strip()
    if not (home.startswith("/") and home.strip("/")):
        # Masked everywhere, "" would hit between every character and "/" every separator.
        raise ValueError(f"home path to mask must be an absolute directory path, got {home!r}")
    home = home.rstrip("/")  # "/home/jane/" must also mask a bare "/home/jane"
    if any(not email.strip() for email in emails):
        # An empty pattern would match between every character and wreck the transcript.
        raise ValueError("empty email address given to mask")
    emails = sorted({*emails, *account_emails(project_dir.glob("**/*.jsonl"))})

    parts = [
        _NOTE.format(
            generated=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            result_chars=TOOL_RESULT_CHARS,
            context_chars=CONTEXT_CHARS,
        )
    ]
    clean = partial(redact, home=home, emails=emails)
    for session in sessions:
        started = _first_timestamp(session) or "unknown start"
        parts.append(f"===== Session {session.stem} (started {started}) =====")
        parts.append(render_session(_log_lines(session), clean=clean))

    parts.append("===== Appendix: subagent logs =====")
    for session in sessions:
        for log in _by_start_time((project_dir / session.stem / "subagents").glob("*.jsonl")):
            parts.append(f"----- Subagent log: {log.relative_to(project_dir)} -----")
            parts.append(
                render_session(_log_lines(log), user_label="MAIN AGENT -> SUBAGENT", clean=clean)
            )

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(redact("\n\n".join(parts) + "\n", home=home, emails=emails), encoding="utf-8")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--project-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--email", action="append", default=[], help="email to mask (repeatable)")
    parser.add_argument("--home", default=str(Path.home()), help="home path to mask")
    args = parser.parse_args(argv)
    export(args.project_dir, args.output, home=args.home, emails=args.email)
    print(f"Wrote {args.output}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())

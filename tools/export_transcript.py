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

_NOTE = """\
TRANSCRIPT: HackerU calculator exam, built with Claude Code
Generated {generated} by tools/export_transcript.py from the raw Claude Code session logs.

Contents: every session recorded for this project, oldest first, followed by the full
logs of subagents (separate AI agents the main session delegated work to) as an appendix.

Labels: USER is the human author. ASSISTANT is the main AI agent. MAIN AGENT -> SUBAGENT
is a prompt the main agent wrote for a subagent. SUBAGENT REPORT is a subagent's final
report, in full.

Nothing is reworded, reordered or removed, except:
- Masked: [REDACTED:email] (the author's email address), [REDACTED:home] (the author's
  home directory path), [REDACTED:secret] (anything shaped like an API token).
- Summarized: each tool call and tool result is one line (results cut to
  {result_chars} characters); injected context such as skill instructions and system
  reminders is cut to {context_chars} characters; empty thinking placeholders are omitted.
"""


def redact(text: str, *, home: str, emails: Sequence[str]) -> str:
    """Mask the home directory path (also in Claude's dashed form), emails and secrets."""
    for form in (home, home.replace("/", "-")):
        # Only as a whole path component: "/home/jane" must not mask "/home/janet".
        text = re.sub(re.escape(form) + r"(?![A-Za-z0-9_.])", "[REDACTED:home]", text)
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


def _text_of(content: Any) -> str:
    """Text of a message/tool-result ``content``: a string or a list of blocks."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(block.get("text", "") for block in content if isinstance(block, dict))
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


def _input_of(block: dict[str, Any]) -> dict[str, Any]:
    tool_input = block.get("input")
    return tool_input if isinstance(tool_input, dict) else {}


def _render_blocks(entry: dict[str, Any], user_label: str) -> list[str]:
    """Render one user/assistant entry as zero or more transcript items."""
    if entry["type"] == "user" and (report := _peer_report(entry)) is not None:
        return [report]
    message = entry.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    blocks = [{"type": "text", "text": content}] if isinstance(content, str) else content or []
    is_user = entry["type"] == "user"
    items: list[str] = []
    for block in blocks:
        if not isinstance(block, dict):
            continue
        kind = block.get("type")
        if kind == "text" and is_user and entry.get("isMeta"):
            items.append(f"[context] {_one_line(block.get('text', ''), CONTEXT_CHARS)}")
        elif kind == "text":
            items.append(f"{user_label if is_user else 'ASSISTANT'}:\n{block.get('text', '')}")
        elif kind == "thinking" and block.get("thinking", "").strip():
            items.append(f"ASSISTANT (thinking):\n{block['thinking']}")
        elif kind == "tool_use" and block.get("name") == "SubagentHandback":
            tool_input = _input_of(block)
            items.append(f"SUBAGENT REPORT:\n{tool_input.get('message', '')}")
        elif kind == "tool_use":
            tool_input = _input_of(block)
            summary = tool_input.get("description") or _one_line(
                json.dumps(tool_input, ensure_ascii=False), TOOL_INPUT_CHARS
            )
            items.append(f"[tool call] {block.get('name', '?')}: {summary}")
        elif kind == "tool_result":
            result = _one_line(_text_of(block.get("content")), TOOL_RESULT_CHARS)
            items.append(f"[tool result] {result}")
    return items


def _render_attachment(entry: dict[str, Any]) -> list[str]:
    """Messages delivered while the model was working: subagent reports, task events."""
    attachment = entry.get("attachment", {})
    if attachment.get("type") != "queued_command":
        return []
    prompt = str(attachment.get("prompt", ""))
    if attachment.get("commandMode") == "task-notification":
        summary = re.search(r"<summary>(.*?)</summary>", prompt, flags=re.DOTALL)
        text = summary.group(1) if summary else prompt
        return [f"[background task] {_one_line(text, CONTEXT_CHARS)}"]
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


def export(project_dir: Path, output: Path, *, home: str, emails: Sequence[str]) -> None:
    """Write the full, redacted transcript of every session in ``project_dir``."""
    sessions = _by_start_time(project_dir.glob("*.jsonl"))
    if not sessions:
        raise FileNotFoundError(f"no session logs (*.jsonl) in {project_dir}")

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

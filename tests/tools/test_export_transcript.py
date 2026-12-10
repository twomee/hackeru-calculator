import json
from pathlib import Path

import pytest

from tools.export_transcript import export, main, redact, render_session

FIXTURE = Path(__file__).parent / "fixtures" / "session.jsonl"
HOME = "/home/jane"
EMAIL = "jane@example.org"

# Built at runtime so no secret-shaped string is ever committed (gitleaks would flag it).
FAKE_SECRETS = [
    "ghp_" + "A1b2C3d4E5" * 3 + "F6g7H8",
    "github_pat_" + "11ABCDEFG0" * 3 + "_xyzXYZ0123456789",
    "sk-ant-" + "api03-" + "Zz9" * 20,
    "AKIA" + "ABCDEFGHIJKLMNOP",
]


# ---------- redact ----------


def test_redact_masks_home_path_in_both_forms() -> None:
    text = "cd /home/jane/project and ~/.claude/projects/-home-jane-project/x.jsonl"
    out = redact(text, home=HOME, emails=[])
    assert "/home/jane" not in out
    assert "-home-jane-" not in out
    assert out.count("[REDACTED:home]") == 2


def test_redact_masks_emails_case_insensitively() -> None:
    out = redact(f"mail {EMAIL} or JANE@EXAMPLE.ORG", home=HOME, emails=[EMAIL])
    assert "example.org" not in out.lower()
    assert out.count("[REDACTED:email]") == 2


@pytest.mark.parametrize("secret", FAKE_SECRETS)
def test_redact_masks_secret_shaped_tokens(secret: str) -> None:
    out = redact(f"token={secret} end", home=HOME, emails=[])
    assert secret not in out
    assert out == "token=[REDACTED:secret] end"


def test_redact_leaves_normal_text_alone() -> None:
    text = "2 + 3 = 5; see docs/adr/0001 and github.com/twomee/hackeru-calculator"
    assert redact(text, home=HOME, emails=[EMAIL]) == text


# ---------- render_session ----------


def rendered() -> str:
    return render_session(FIXTURE.read_text().splitlines())


def test_render_labels_entries_in_order() -> None:
    out = rendered()
    order = [
        "USER:\nBuild a calculator.",
        "[context] Base directory for this skill",
        "ASSISTANT (thinking):\nThe user wants a calculator.",
        "ASSISTANT:\nSure. Which interface do you want?",
        "[tool call] Bash: List the project folder",
        "[unreadable log line]",
        "[tool result] README.md src",
        "SUBAGENT / SESSION MESSAGE:\n<agent-message",
        '[background task] Agent "Review" finished',
    ]
    positions = [out.index(marker) for marker in order]
    assert positions == sorted(positions)


def test_render_prefixes_entries_with_timestamps() -> None:
    assert "[2026-12-10 10:00:00 UTC] USER:" in rendered()


def test_render_skips_empty_thinking_and_irrelevant_entries() -> None:
    out = rendered()
    assert out.count("ASSISTANT (thinking):") == 1
    assert "irrelevant" not in out
    assert "stop_hook_summary" not in out


def test_render_truncates_long_tool_results() -> None:
    line = next(line for line in rendered().splitlines() if "[tool result]" in line)
    assert len(line) < 260
    assert line.endswith("…")


def test_render_summarizes_tool_input_without_description() -> None:
    entry = {
        "type": "assistant",
        "timestamp": "2026-12-10T10:00:00.000Z",
        "message": {
            "content": [{"type": "tool_use", "name": "Read", "input": {"file_path": "/a/b.py"}}]
        },
    }
    assert '[tool call] Read: {"file_path": "/a/b.py"}' in render_session([json.dumps(entry)])


def test_render_tool_result_given_as_block_list() -> None:
    entry = {
        "type": "user",
        "timestamp": "2026-12-10T10:00:00.000Z",
        "message": {
            "content": [{"type": "tool_result", "content": [{"type": "text", "text": "ok"}]}]
        },
    }
    assert "[tool result] ok" in render_session([json.dumps(entry)])


# ---------- export ----------


def make_project(tmp_path: Path) -> Path:
    project = tmp_path / "project"
    later, earlier = project / "bbb.jsonl", project / "aaa-later-name.jsonl"
    project.mkdir()
    fixture = FIXTURE.read_text()
    later.write_text(fixture)  # 10:00 on 2026-12-10
    earlier.write_text(fixture.replace("2026-12-10T10:", "2026-12-09T09:"))  # a day earlier
    subagents = project / "bbb" / "subagents"
    subagents.mkdir(parents=True)
    (subagents / "agent-x1.jsonl").write_text(fixture)
    (project / "bbb.desktop-released.json").write_text("{}")  # not a session log
    return project


def test_export_orders_sessions_and_appends_subagents(tmp_path: Path) -> None:
    output = tmp_path / "out" / "TRANSCRIPT.txt"
    export(make_project(tmp_path), output, home=HOME, emails=[EMAIL])
    text = output.read_text()
    first = text.index("===== Session aaa-later-name")
    second = text.index("===== Session bbb")
    appendix = text.index("===== Appendix: subagent logs =====")
    sub = text.index("----- Subagent log: bbb/subagents/agent-x1.jsonl -----")
    assert first < second < appendix < sub


def test_export_starts_with_redaction_note_and_leaks_nothing(tmp_path: Path) -> None:
    output = tmp_path / "TRANSCRIPT.txt"
    export(make_project(tmp_path), output, home=HOME, emails=[EMAIL])
    text = output.read_text()
    assert text.startswith("TRANSCRIPT")
    assert "[REDACTED:email]" in text.split("=====", 1)[0]  # the note explains the markers
    assert EMAIL not in text
    assert "/home/jane" not in text


def test_export_fails_loudly_without_sessions(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="no session logs"):
        export(tmp_path, tmp_path / "out.txt", home=HOME, emails=[])


def test_main_cli(tmp_path: Path) -> None:
    output = tmp_path / "T.txt"
    code = main(
        [
            "--project-dir",
            str(make_project(tmp_path)),
            "--output",
            str(output),
            "--email",
            EMAIL,
            "--home",
            HOME,
        ]
    )
    assert code == 0
    assert "===== Session" in output.read_text()


def test_render_tolerates_missing_fields_and_blank_lines() -> None:
    entries = [
        "",
        json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "hi"}]}}),
        json.dumps(
            {
                "type": "user",
                "timestamp": "2026-12-10T10:00:00Z",
                "message": {"content": [{"type": "tool_result", "content": None}]},
            }
        ),
    ]
    out = render_session(entries)
    assert "[unknown time] ASSISTANT:\nhi" in out
    assert "[tool result] " in out
    assert "[unreadable log line]" not in out


def test_export_handles_session_without_timestamps(tmp_path: Path) -> None:
    project = tmp_path / "p"
    project.mkdir()
    (project / "s.jsonl").write_text('{not json\n[1, 2]\n{"type": "system"}\n')
    output = tmp_path / "T.txt"
    export(project, output, home=HOME, emails=[])
    assert "===== Session s (started unknown start) =====" in output.read_text()

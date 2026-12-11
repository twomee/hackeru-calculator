import json
from pathlib import Path

import pytest

from tools.export_transcript import account_emails, export, main, redact, render_session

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


# ---------- formats found in the real logs (review of PR #9) ----------


def entry(**fields: object) -> str:
    return json.dumps({"timestamp": "2026-12-10T10:00:00Z"} | fields)


def test_peer_report_is_rendered_in_full() -> None:
    report = "Review: " + "finding " * 100  # far longer than the context cut-off
    line = entry(
        type="user",
        isMeta=True,
        origin={"kind": "peer", "name": "general-purpose", "handbackReportText": report},
        message={"content": "Another Claude session sent a message: <wrapper>"},
    )
    out = render_session([line])
    assert f"SUBAGENT REPORT (general-purpose):\n{report}" in out
    assert "[context]" not in out


def test_subagent_handback_call_is_rendered_in_full() -> None:
    report = "Final report: " + "detail " * 100
    line = entry(
        type="assistant",
        message={
            "content": [
                {"type": "tool_use", "name": "SubagentHandback", "input": {"message": report}}
            ]
        },
    )
    assert f"SUBAGENT REPORT:\n{report}" in render_session([line])


def test_unicode_line_separators_inside_entries_do_not_split_them(tmp_path: Path) -> None:
    text = "first part second part\x85third\x0cfourth"
    project = tmp_path / "p"
    project.mkdir()
    raw = json.dumps(  # unescaped, as Claude Code writes them
        {"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}},
        ensure_ascii=False,
    )
    assert "\u2028" in raw
    (project / "s.jsonl").write_text(raw + "\n", encoding="utf-8")
    output = tmp_path / "T.txt"
    export(project, output, home=HOME, emails=[])
    body = output.read_text(encoding="utf-8").split("=====", 1)[1]  # after the header note
    assert "[unreadable log line]" not in body
    assert text in body


def test_subagent_logs_label_the_main_agents_prompt(tmp_path: Path) -> None:
    output = tmp_path / "T.txt"
    export(make_project(tmp_path), output, home=HOME, emails=[EMAIL])
    main_part, appendix = output.read_text().split("===== Appendix: subagent logs =====")
    assert "USER:\nBuild a calculator." in main_part
    assert "USER:" not in appendix
    assert "MAIN AGENT -> SUBAGENT:\nBuild a calculator." in appendix


def test_secrets_are_redacted_before_truncation() -> None:
    secret = FAKE_SECRETS[0]
    long_result = "x" * 190 + " " + secret  # the token straddles the 200-character cut
    line = entry(
        type="user", message={"content": [{"type": "tool_result", "content": long_result}]}
    )
    out = render_session([line], clean=lambda text: redact(text, home=HOME, emails=[]))
    assert secret[:8] not in out  # not even a prefix of the token survives


def test_home_path_is_masked_even_when_more_letters_follow() -> None:
    # Masking "/home/janet" as well is harmless; leaving "/home/jane" visible in
    # "/home/janex" (or its dashed form) would leak the real path.
    out = redact("/home/jane/x and /home/janex and -home-janex", home=HOME, emails=[])
    assert out == "[REDACTED:home]/x and [REDACTED:home]x and [REDACTED:home]x"


@pytest.mark.parametrize(
    "line",
    [
        entry(type="user", timestamp="not-a-time", message={"content": "hi"}),
        entry(type="user", message="a plain string instead of an object"),
        entry(type="assistant", message={"content": ["a string block", 42]}),
        entry(type="assistant", message={"content": [{"type": "tool_use", "input": "oops"}]}),
        entry(
            type="assistant",
            message={"content": [{"type": "tool_use", "name": "SubagentHandback", "input": 7}]},
        ),
        entry(type="attachment", attachment="not an object"),
        entry(type="assistant", message={"content": [{"type": "thinking", "thinking": None}]}),
        entry(type="user", isMeta=True, message={"content": [{"type": "text", "text": None}]}),
        entry(
            type="user",
            message={"content": [{"type": "tool_result", "content": [{"text": None}]}]},
        ),
        entry(
            type="assistant",
            message={"content": [{"type": "tool_use", "name": "AskUserQuestion", "input": {}}]},
        ),
        entry(
            type="user",
            toolUseResult={"answers": "nope"},
            message={"content": [{"type": "tool_result", "content": "x"}]},
        ),
    ],
)
def test_malformed_entries_do_not_crash(line: str) -> None:
    render_session([line])  # must not raise


# ---------- second review round ----------


def test_account_emails_from_session_context_are_masked(tmp_path: Path) -> None:
    # Claude Code injects the account email (which may differ from the git email) into
    # each session; an auto-generated summary can quote it.
    account = "someone.else@example.net"
    project = tmp_path / "project"
    (project / "s1" / "subagents").mkdir(parents=True)
    (project / "s1.jsonl").write_text(
        entry(type="attachment", attachment={"type": "session_context", "context": {}})
        + "\n"
        + entry(type="user", message={"content": f"the user's email is {account}"})
        + "\n"
    )
    (project / "s1" / "subagents" / "agent-a.jsonl").write_text(
        entry(
            type="attachment",
            # The real field holds the address followed by a sentence about it.
            attachment={
                "type": "session_context",
                "context": {"userEmail": f"{account}. Treat this email address as private."},
            },
        )
        + "\n"
    )
    output = tmp_path / "T.txt"
    export(project, output, home=HOME, emails=[EMAIL])
    text = output.read_text()
    assert account not in text
    assert "[REDACTED:email]" in text.split("=====", 1)[1]


def test_ask_user_question_and_answers_are_rendered_in_full() -> None:
    question = "Where should the code live? " + "q" * 200
    ask = entry(
        type="assistant",
        message={
            "content": [
                {
                    "type": "tool_use",
                    "name": "AskUserQuestion",
                    "input": {
                        "questions": [
                            {
                                "question": question,
                                "options": [
                                    {"label": "New public repo", "description": "d1"},
                                    {"label": "Existing repo", "description": "d2"},
                                ],
                            }
                        ]
                    },
                }
            ]
        },
    )
    answer = entry(
        type="user",
        toolUseResult={"questions": [], "answers": {question: "New public repo"}},
        message={"content": [{"type": "tool_result", "content": "Your questions... " * 30}]},
    )
    out = render_session([ask, answer])
    assert f"ASSISTANT (question for the user):\n{question}" in out
    assert "- New public repo: d1" in out
    assert "- Existing repo: d2" in out
    assert f"USER (answer):\n{question}\n-> New public repo" in out
    assert "Your questions..." not in out


def test_end_of_turn_box_is_rendered_in_full() -> None:
    recap = "Task done. " + "r" * 200
    line = entry(
        type="assistant",
        message={
            "content": [
                {
                    "type": "tool_use",
                    "name": "mcp__ccd_turn__wrap_up",
                    "input": {
                        "recap": recap,
                        "ask": "Merge it?",
                        "actions": [{"label": "Merged, continue"}, {"action": "commit"}],
                    },
                }
            ]
        },
    )
    out = render_session([line])
    assert f"ASSISTANT (end-of-turn box):\n{recap}\nQuestion: Merge it?" in out
    assert "Buttons: Merged, continue | commit" in out


def test_compaction_summary_is_not_labeled_as_the_user() -> None:
    line = entry(type="user", isCompactSummary=True, message={"content": "Summary: lots"})
    out = render_session([line])
    assert "CONTEXT SUMMARY (auto-generated by Claude Code):\nSummary: lots" in out
    assert "USER:" not in out


def test_task_notification_is_not_labeled_as_the_user() -> None:
    line = entry(
        type="user",
        origin={"kind": "task-notification"},
        message={
            "content": "<task-notification><summary>Agent finished</summary></task-notification>"
        },
    )
    out = render_session([line])
    assert "[background task] Agent finished" in out
    assert "USER:" not in out


def test_images_leave_a_placeholder() -> None:
    line = entry(
        type="user",
        message={"content": [{"type": "image", "source": {}}, {"type": "document"}]},
    )
    out = render_session([line])
    assert "[image omitted]" in out
    assert "[document omitted]" in out


def test_export_redacts_before_truncation(tmp_path: Path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    secret = FAKE_SECRETS[0]
    (project / "s.jsonl").write_text(
        entry(
            type="user",
            message={"content": [{"type": "tool_result", "content": "x" * 190 + " " + secret}]},
        )
        + "\n"
    )
    output = tmp_path / "T.txt"
    export(project, output, home=HOME, emails=[])
    assert secret[:8] not in output.read_text()


def test_end_of_turn_box_with_only_a_recap() -> None:
    line = entry(
        type="assistant",
        message={
            "content": [
                {"type": "tool_use", "name": "mcp__ccd_turn__wrap_up", "input": {"recap": "Done."}}
            ]
        },
    )
    out = render_session([line])
    assert out.endswith("ASSISTANT (end-of-turn box):\nDone.")


def test_malformed_session_context_is_ignored(tmp_path: Path) -> None:
    lines = [
        '{"type": "attachment", "attachment": {"type": "session_context"}}',  # no context
        '{"type": "attachment", "attachment": {"type": "session_context", '
        '"context": {"userEmail": 5}}}',  # not a string
        '{"type": "session_context", broken json',
    ]
    log = tmp_path / "s.jsonl"
    log.write_text("\n".join(lines) + "\n")
    assert account_emails([log]) == set()


def test_home_path_at_the_end_of_a_sentence_is_masked() -> None:
    assert redact("I work in /home/jane.", home=HOME, emails=[]) == "I work in [REDACTED:home]."


def test_dashed_home_form_matches_claude_folder_naming() -> None:
    # Claude Code replaces every non-alphanumeric character, not just "/".
    out = redact("projects/-home-jane-doe-project", home="/home/jane.doe", emails=[])
    assert out == "projects/[REDACTED:home]-project"


@pytest.mark.parametrize("bad", ["", "   "])
def test_empty_email_is_rejected(tmp_path: Path, bad: str) -> None:
    with pytest.raises(ValueError, match="empty email"):
        export(make_project(tmp_path), tmp_path / "T.txt", home=HOME, emails=[bad])


@pytest.mark.parametrize("bad", ["", "   ", "/", "home"])
def test_home_that_is_not_an_absolute_directory_path_is_rejected(tmp_path: Path, bad: str) -> None:
    # Masked everywhere, "" would hit between every character and "/" every separator.
    with pytest.raises(ValueError, match="home path to mask"):
        export(make_project(tmp_path), tmp_path / "T.txt", home=bad, emails=[])


def test_home_with_a_trailing_slash_still_masks_the_bare_path(tmp_path: Path) -> None:
    project = make_project(tmp_path)
    (project / "extra.jsonl").write_text(
        entry(type="user", message={"content": "cwd is /home/jane"}) + "\n"
    )
    for home in (HOME + "/", HOME + "/ "):
        export(project, tmp_path / "T.txt", home=home, emails=[])
        assert "/home/jane" not in (tmp_path / "T.txt").read_text(), repr(home)

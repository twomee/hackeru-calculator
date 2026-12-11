import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "tools" / "package_submission.sh"
FIXTURE = Path(__file__).parent / "fixtures" / "session.jsonl"
GIT = [
    "git",
    "-c",
    "user.name=Test",
    "-c",
    "user.email=test@example.org",
    "-c",
    "commit.gpgsign=false",
]


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A tiny git repo with the packaging tools, standing in for the real project."""
    root = tmp_path / "hackeru-calculator"
    (root / "tools").mkdir(parents=True)
    for name in ("__init__.py", "export_transcript.py", "package_submission.sh"):
        shutil.copy2(REPO_ROOT / "tools" / name, root / "tools" / name)
    (root / "README.md").write_text("# demo\n")
    (root / ".gitignore").write_text("dist/\n")
    subprocess.run([*GIT, "init", "-q", "-b", "main"], cwd=root, check=True)
    subprocess.run(
        [*GIT, "remote", "add", "origin", "https://github.com/example/demo.git"],
        cwd=root,
        check=True,
    )
    subprocess.run([*GIT, "add", "-A"], cwd=root, check=True)
    subprocess.run([*GIT, "commit", "-q", "-m", "init"], cwd=root, check=True)
    # As if main had been pushed: origin/main points at the same commit.
    subprocess.run([*GIT, "update-ref", "refs/remotes/origin/main", "HEAD"], cwd=root, check=True)
    return root


@pytest.fixture
def project_dir(tmp_path: Path) -> Path:
    logs = tmp_path / "logs"
    logs.mkdir()
    shutil.copy2(FIXTURE, logs / "session.jsonl")
    return logs


@pytest.fixture
def pdf(tmp_path: Path) -> Path:
    path = tmp_path / "my questionnaire.pdf"
    path.write_bytes(b"%PDF-1.4\n%fake\n1 0 obj << >> endobj\ntrailer << >>\n%%EOF\n")
    return path


def package(
    repo: Path, *args: str, gitleaks_exit: int | None = 0, cwd: Path | None = None
) -> subprocess.CompletedProcess[str]:
    """Run the script with a minimal PATH. ``gitleaks`` is a stub that records its
    arguments and exits with ``gitleaks_exit`` (``None``: no gitleaks installed)."""
    path = "/usr/bin:/bin"
    if gitleaks_exit is not None:
        bin_dir = repo.parent / "stub-bin"
        bin_dir.mkdir(exist_ok=True)
        stub = bin_dir / "gitleaks"
        stub.write_text(
            f'#!/bin/sh\necho "$@" >> "{repo.parent}/gitleaks-calls"\nexit {gitleaks_exit}\n'
        )
        stub.chmod(0o755)
        path = f"{bin_dir}:{path}"
    return subprocess.run(
        ["bash", str(repo / "tools" / "package_submission.sh"), *args],
        cwd=cwd or repo,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
        env={"PATH": path, "PYTHON": sys.executable, "HOME": str(repo.parent)},
    )


def default_args(pdf: Path, project_dir: Path) -> list[str]:
    return ["--questionnaire", str(pdf), "--email", "a@b.c", "--project-dir", str(project_dir)]


def test_builds_zip_with_history_transcript_and_questionnaire(
    repo: Path, project_dir: Path, pdf: Path
) -> None:
    result = package(
        repo,
        "--questionnaire",
        str(pdf),
        "--email",
        "jane@example.org",
        "--project-dir",
        str(project_dir),
    )
    assert result.returncode == 0, result.stderr
    archive = repo / "dist" / "hackeru-calculator-submission.zip"
    assert str(archive.relative_to(repo)) in result.stdout
    names = set(zipfile.ZipFile(archive).namelist())
    for expected in ["README.md", ".git/HEAD", "TRANSCRIPT.txt", "questionnaire.pdf"]:
        assert f"hackeru-calculator/{expected}" in names
    with zipfile.ZipFile(archive) as zf:
        transcript = zf.read("hackeru-calculator/TRANSCRIPT.txt").decode()
        git_config = zf.read("hackeru-calculator/.git/config").decode()
    assert "jane@example.org" not in transcript
    assert "[REDACTED:email]" in transcript
    assert "https://github.com/example/demo.git" in git_config
    assert str(repo) not in git_config  # no local path (and so no home directory) leaks


def test_missing_questionnaire_fails(repo: Path, project_dir: Path, tmp_path: Path) -> None:
    result = package(
        repo,
        "--questionnaire",
        str(tmp_path / "nope.pdf"),
        "--email",
        "a@b.c",
        "--project-dir",
        str(project_dir),
    )
    assert result.returncode != 0
    assert "questionnaire not found" in result.stderr


def test_non_pdf_questionnaire_fails(repo: Path, project_dir: Path, tmp_path: Path) -> None:
    fake = tmp_path / "q.pdf"
    fake.write_text("not a pdf")
    result = package(
        repo, "--questionnaire", str(fake), "--email", "a@b.c", "--project-dir", str(project_dir)
    )
    assert result.returncode != 0
    assert "is not a PDF" in result.stderr


def test_dirty_tree_fails(repo: Path, project_dir: Path, pdf: Path) -> None:
    (repo / "README.md").write_text("changed\n")
    result = package(
        repo, "--questionnaire", str(pdf), "--email", "a@b.c", "--project-dir", str(project_dir)
    )
    assert result.returncode != 0
    assert "uncommitted changes" in result.stderr


def test_oversized_zip_fails(repo: Path, project_dir: Path, pdf: Path) -> None:
    pdf.write_bytes(b"%PDF-1.4\n" + os.urandom(6 * 1024 * 1024))  # random bytes don't compress
    result = package(
        repo, "--questionnaire", str(pdf), "--email", "a@b.c", "--project-dir", str(project_dir)
    )
    assert result.returncode != 0
    assert "larger than 5 MB" in result.stderr


def test_usage_error(repo: Path) -> None:
    result = package(repo, "--bogus")
    assert result.returncode != 0
    assert "usage:" in result.stderr


def test_transcript_is_scanned_for_secrets(repo: Path, project_dir: Path, pdf: Path) -> None:
    result = package(repo, *default_args(pdf, project_dir))
    assert result.returncode == 0, result.stderr
    calls = (repo.parent / "gitleaks-calls").read_text()
    assert "--no-git" in calls
    assert "TRANSCRIPT.txt" in calls


def test_secret_in_transcript_fails(repo: Path, project_dir: Path, pdf: Path) -> None:
    result = package(repo, *default_args(pdf, project_dir), gitleaks_exit=1)
    assert result.returncode != 0
    assert "secrets found in dist/TRANSCRIPT.txt" in result.stderr
    assert not (repo / "dist" / "hackeru-calculator-submission.zip").exists()


def test_missing_tool_fails_before_doing_anything(repo: Path, project_dir: Path, pdf: Path) -> None:
    result = package(repo, *default_args(pdf, project_dir), gitleaks_exit=None)
    assert result.returncode != 0
    assert "required tool not found: gitleaks" in result.stderr
    assert not (repo / "dist").exists()


def test_runs_from_a_subdirectory(repo: Path, project_dir: Path, pdf: Path) -> None:
    result = package(repo, *default_args(pdf, project_dir), cwd=repo / "tools")
    assert result.returncode == 0, result.stderr
    assert (repo / "dist" / "hackeru-calculator-submission.zip").exists()


def test_must_be_on_main(repo: Path, project_dir: Path, pdf: Path) -> None:
    subprocess.run([*GIT, "checkout", "-q", "-b", "feature"], cwd=repo, check=True)
    result = package(repo, *default_args(pdf, project_dir))
    assert result.returncode != 0
    assert "must be on main" in result.stderr


def test_default_project_dir_matches_claude_naming(
    repo: Path, project_dir: Path, pdf: Path
) -> None:
    # Claude Code names the log folder after the project path with every character
    # that isn't a letter or digit replaced by "-" (pytest's tmp_path contains "_").
    assert "_" in str(repo)
    name = "".join(ch if ch.isascii() and ch.isalnum() else "-" for ch in str(repo))
    logs = repo.parent / ".claude" / "projects" / name
    shutil.copytree(project_dir, logs)
    result = package(repo, "--questionnaire", str(pdf), "--email", "a@b.c")
    assert result.returncode == 0, result.stderr


def test_every_email_given_is_masked(repo: Path, project_dir: Path, pdf: Path) -> None:
    result = package(
        repo,
        "--questionnaire",
        str(pdf),
        "--email",
        "jane@example.org",  # first, so a "last one wins" bug can't pass this test
        "--email",
        "a@b.c",
        "--project-dir",
        str(project_dir),
    )
    assert result.returncode == 0, result.stderr
    transcript = (repo / "dist" / "TRANSCRIPT.txt").read_text()
    assert "jane@example.org" not in transcript


def test_size_limit_is_five_million_bytes(repo: Path, project_dir: Path, pdf: Path) -> None:
    # Over 5,000,000 bytes but under 5 MiB (5,242,880): "5 MB" read strictly must fail.
    pdf.write_bytes(b"%PDF-1.4\n" + os.urandom(5_100_000))
    result = package(repo, *default_args(pdf, project_dir))
    assert result.returncode != 0
    assert "larger than 5 MB" in result.stderr


def test_relative_paths_work_from_a_subdirectory(repo: Path, project_dir: Path, pdf: Path) -> None:
    tools = repo / "tools"
    result = package(
        repo,
        "--questionnaire",
        os.path.relpath(pdf, tools),
        "--email",
        "a@b.c",
        "--project-dir",
        os.path.relpath(project_dir, tools),
        cwd=tools,
    )
    assert result.returncode == 0, result.stderr


def test_empty_email_is_a_usage_error(repo: Path, project_dir: Path, pdf: Path) -> None:
    result = package(
        repo, "--questionnaire", str(pdf), "--email", "", "--project-dir", str(project_dir)
    )
    assert result.returncode != 0
    assert "usage:" in result.stderr


def test_email_without_a_value_is_a_usage_error(repo: Path, pdf: Path) -> None:
    result = package(repo, "--questionnaire", str(pdf), "--email")
    assert result.returncode != 0
    assert "usage:" in result.stderr
    assert "unbound variable" not in result.stderr


def test_main_must_be_pushed(repo: Path, project_dir: Path, pdf: Path) -> None:
    # The ZIP's history should be the history on GitHub, not local commits nobody can see.
    subprocess.run([*GIT, "commit", "-q", "--allow-empty", "-m", "local"], cwd=repo, check=True)
    result = package(repo, *default_args(pdf, project_dir))
    assert result.returncode != 0
    assert "main is not the same as origin/main" in result.stderr
    assert not (repo / "dist").exists()


def test_missing_origin_main_says_to_fetch(repo: Path, project_dir: Path, pdf: Path) -> None:
    subprocess.run([*GIT, "update-ref", "-d", "refs/remotes/origin/main"], cwd=repo, check=True)
    result = package(repo, *default_args(pdf, project_dir))
    assert result.returncode != 0
    assert "no origin/main" in result.stderr

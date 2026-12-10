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


def package(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(repo / "tools" / "package_submission.sh"), *args],
        cwd=repo,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
        env={"PATH": "/usr/bin:/bin", "PYTHON": sys.executable, "HOME": str(repo.parent)},
    )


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

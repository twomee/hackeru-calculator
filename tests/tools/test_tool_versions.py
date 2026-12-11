"""The ruff that CI installs must be the ruff the pre-commit hook runs.

Otherwise a new ruff release can fail CI's format check while the local hook passes (or
the other way round). Dependabot bumps the two files in separate PRs; this test makes
each of those PRs fail until both say the same version.
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_ruff_version_is_the_same_in_pyproject_and_pre_commit() -> None:
    pyproject = (REPO_ROOT / "pyproject.toml").read_text()
    pre_commit = (REPO_ROOT / ".pre-commit-config.yaml").read_text()

    pinned = re.search(r'"ruff==([0-9.]+)"', pyproject)
    hook = re.search(r"ruff-pre-commit[\s\S]*?rev: v([0-9.]+)", pre_commit)

    assert pinned is not None, "pyproject.toml must pin ruff exactly (ruff==X.Y.Z)"
    assert hook is not None
    assert pinned[1] == hook[1], f"pyproject has ruff {pinned[1]}, pre-commit has {hook[1]}"

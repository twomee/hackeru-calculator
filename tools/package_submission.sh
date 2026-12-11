#!/usr/bin/env bash
# Build the exam submission ZIP: the repository (with its full git history), a freshly
# exported transcript, and the candidate questionnaire PDF. Fails if the ZIP is > 5 MB.
#
# Usage:
#   tools/package_submission.sh --questionnaire <file.pdf> --email <address> \
#       [--email <another address>]... [--project-dir <claude session log dir>]
#
# Run on a clean checkout of main (from anywhere inside the repository). Needs git, zip,
# file and gitleaks: the transcript is scanned for secrets before it is packaged.
set -euo pipefail

readonly MAX_BYTES=5000000 # "5 MB" read strictly (5 MiB would be 5,242,880)
readonly NAME="hackeru-calculator"
readonly OUTPUT="dist/${NAME}-submission.zip"
PYTHON="${PYTHON:-python3}"

usage() {
  echo "usage: $0 --questionnaire <file.pdf> --email <address>... [--project-dir <dir>]" >&2
  exit 2
}

fail() {
  echo "error: $*" >&2
  exit 1
}

for tool in git zip file gitleaks; do
  command -v "$tool" >/dev/null || fail "required tool not found: $tool"
done

# Work from the repository root, so relative paths (dist/, tools/) mean the same thing
# wherever the script was started. Resolve the questionnaire path first.
repo_root="$(git rev-parse --show-toplevel)" || fail "not inside a git repository"

questionnaire=""
emails=() # repeatable: e.g. the git email and the Claude account email
# Claude Code stores this project's session logs in a folder named after the project
# path, with every character that isn't a letter or digit replaced by "-".
project_dir="${HOME}/.claude/projects/$(printf '%s' "$repo_root" | sed 's/[^A-Za-z0-9]/-/g')"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --questionnaire) questionnaire="${2:-}"; shift 2 || usage ;;
    --email)
      [[ -n "${2:-}" && -n "${2// /}" ]] || usage # an empty address would mask everything
      emails+=(--email "$2")
      shift 2
      ;;
    --project-dir) project_dir="${2:-}"; shift 2 || usage ;;
    *) usage ;;
  esac
done
[[ -n "$questionnaire" && ${#emails[@]} -gt 0 ]] || usage

# Make relative paths given on the command line absolute before changing directory.
[[ "$questionnaire" == /* ]] || questionnaire="$PWD/$questionnaire"
[[ "$project_dir" == /* ]] || project_dir="$PWD/$project_dir"
cd "$repo_root"

[[ -f "$questionnaire" ]] || fail "questionnaire not found: $questionnaire"
[[ "$(file --brief --mime-type "$questionnaire")" == "application/pdf" ]] ||
  fail "questionnaire is not a PDF: $questionnaire"
[[ -d "$project_dir" ]] || fail "session log directory not found: $project_dir"
[[ "$(git branch --show-current)" == "main" ]] ||
  fail "must be on main (the submission is the merged code), not $(git branch --show-current)"
[[ -z "$(git status --porcelain)" ]] ||
  fail "working tree has uncommitted changes; commit or stash them first"
# Compared with the last fetched origin/main (no network): run `git pull` first if unsure.
git rev-parse --verify --quiet origin/main >/dev/null ||
  fail "no origin/main; add the GitHub remote and run git fetch first"
[[ "$(git rev-parse main)" == "$(git rev-parse origin/main)" ]] ||
  fail "main is not the same as origin/main; push (or pull) first, so the ZIP matches GitHub"

echo "Exporting transcript..."
"$PYTHON" -m tools.export_transcript \
  --project-dir "$project_dir" --output dist/TRANSCRIPT.txt "${emails[@]}"

echo "Scanning transcript for secrets..."
gitleaks detect --no-git --redact --no-banner --source dist/TRANSCRIPT.txt ||
  fail "secrets found in dist/TRANSCRIPT.txt (see the gitleaks report above); not packaging"

staging="$(mktemp -d)"
trap 'rm -rf "$staging"' EXIT

echo "Staging repository with full history..."
git clone --quiet . "$staging/$NAME"
# The clone's origin is this checkout's local path (which contains the home directory);
# point it back at the public remote instead.
git -C "$staging/$NAME" remote set-url origin "$(git remote get-url origin)"
cp dist/TRANSCRIPT.txt "$staging/$NAME/TRANSCRIPT.txt"
cp "$questionnaire" "$staging/$NAME/questionnaire.pdf"

mkdir -p dist
rm -f "$OUTPUT"
(cd "$staging" && zip -qr -X "$OLDPWD/$OUTPUT" "$NAME")

size="$(wc -c <"$OUTPUT" | tr -d ' ')"
if ((size > MAX_BYTES)); then
  rm -f "$OUTPUT"
  fail "ZIP is ${size} bytes, larger than 5 MB (${MAX_BYTES} bytes)"
fi
echo "Created $OUTPUT (${size} bytes)"

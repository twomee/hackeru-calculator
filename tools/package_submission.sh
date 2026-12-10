#!/usr/bin/env bash
# Build the exam submission ZIP: the repository (with its full git history), a freshly
# exported transcript, and the candidate questionnaire PDF. Fails if the ZIP is > 5 MB.
#
# Usage:
#   tools/package_submission.sh --questionnaire <file.pdf> --email <address> \
#       [--project-dir <claude session log dir>]
#
# Run from the repository root, on a clean working tree (normally main).
set -euo pipefail

readonly MAX_BYTES=$((5 * 1024 * 1024))
readonly NAME="hackeru-calculator"
readonly OUTPUT="dist/${NAME}-submission.zip"
PYTHON="${PYTHON:-python3}"

usage() {
  echo "usage: $0 --questionnaire <file.pdf> --email <address> [--project-dir <dir>]" >&2
  exit 2
}

fail() {
  echo "error: $*" >&2
  exit 1
}

questionnaire=""
email=""
# Claude Code stores this project's session logs under a name derived from its path.
project_dir="${HOME}/.claude/projects/$(pwd | tr '/' '-')"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --questionnaire) questionnaire="${2:-}"; shift 2 || usage ;;
    --email) email="${2:-}"; shift 2 || usage ;;
    --project-dir) project_dir="${2:-}"; shift 2 || usage ;;
    *) usage ;;
  esac
done
[[ -n "$questionnaire" && -n "$email" ]] || usage

[[ -f "$questionnaire" ]] || fail "questionnaire not found: $questionnaire"
[[ "$(file --brief --mime-type "$questionnaire")" == "application/pdf" ]] ||
  fail "questionnaire is not a PDF: $questionnaire"
[[ -d "$project_dir" ]] || fail "session log directory not found: $project_dir"
[[ -z "$(git status --porcelain)" ]] ||
  fail "working tree has uncommitted changes; commit or stash them first"

echo "Exporting transcript..."
"$PYTHON" -m tools.export_transcript \
  --project-dir "$project_dir" --output dist/TRANSCRIPT.txt --email "$email"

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

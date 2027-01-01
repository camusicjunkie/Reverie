#!/bin/sh
# Makes .githooks/pre-commit run in every Claude Code session. Each cloud
# session is a fresh clone, so a once-per-clone setup step never gets done there.
set -e
cd "${CLAUDE_PROJECT_DIR:-.}"

git config core.hooksPath .githooks

# The hook needs ruff and pytest. Install them in the cloud only, where the
# container is ours to change, and only when what gets installed has changed.
[ "${CLAUDE_CODE_REMOTE:-}" = "true" ] || exit 0

# Kept beside the packages, so it disappears when they do.
hashes="$(python -I -c 'import sysconfig; print(sysconfig.get_path("purelib"))')/.reverie-session-start.sha256"
if ! sha256sum --check --status "$hashes" 2>/dev/null; then
    rm -f "$hashes"
    python -m pip install --quiet --root-user-action=ignore -e ".[dev]" >&2
    sha256sum .claude/hooks/session-start.sh pyproject.toml > "$hashes"
fi

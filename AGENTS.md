# Reverie

A hierarchical configuration data layer for Ansible — layered data where the
specific overrides the general, with declared per-key merge behaviour.

The design spec is charted as a wayfinder map:
[Reverie Design Spec](https://github.com/camusicjunkie/Reverie/issues/1).

## Agent skills

### Issue tracker

GitHub Issues on `camusicjunkie/Reverie`, via the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

The five canonical roles, each label string equal to its name. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context — `CONTEXT.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.

### Checks

`.githooks/pre-commit` regenerates `docs/spec-registry.md`, rejects tracked Markdown, YAML and Python that is not valid UTF-8 (`scripts/check_utf8.py`), then runs ruff and pytest; CI runs the same. Claude Code enables it at session start (`.claude/hooks/session-start.sh`); anywhere else, run `git config core.hooksPath .githooks` once per clone.

For a behaviour-preserving change (a refactor, a module move), `python scripts/compare_to_head.py` diffs every fixture's `compile` and `rsop` output against HEAD.

# Current task — reapermap

- **Task:** Upgrade to tree-sitter-language-pack 2.2 (v0.4.0) with a golden no-regression check over 17 repos
- **Prompt file / request:** chat 2026-12-20 ("modernize ... no regressions in what reapermap finds")
- **Branch:** claude/dec-20th-reapermap-upgrade-bench
- **PR:** (pending)
- **Current phase:** 3 (PR)
- **Assets:** 3DModelsWork/reapermap/
- **Updated:** 2026-12-20

Process: ~/.claude/skills/dev-phases/CONVENTIONS.md. Each phase appends a hand-off section below.

## Phase 2 hand-off (2026-12-20)
- Deleted merged branches: claude/project-completion-install-37a292, claude/relaxed-cannon-jxd00n, privrepomap-v0.2.
- grep-ast decision (Fable): keep grep-ast 0.9.0 behind `_grep_ast.py` shim; ast-grep is a possible follow-up spike only if GDScript works via dynamic languages.
- Golden check: 17/17 repos identical in index, queries, `map` and search; only classic-map tie order changed (fixed a PYTHONHASHSEED nondeterminism). See BENCHMARKS.md.
- After merging, run `uv tool install --reinstall --python 3.13 .` and `privrepomap setup` (grammar cache is per pack version).

# Current task — reapermap

- **Task:** Upgrade to tree-sitter-language-pack 2.2 (v0.4.0) with a golden no-regression check over 17 repos
- **Prompt file / request:** chat 2026-12-20 ("modernize ... no regressions in what reapermap finds")
- **Branch:** claude/v040-review (review fixes; v0.4.0 itself merged in PR #6)
- **PR:** #6 merged; review-fix PR below
- **Current phase:** 5 (wrap-up)
- **Assets:** 3DModelsWork/reapermap/
- **Updated:** 2026-12-20

Process: ~/.claude/skills/dev-phases/CONVENTIONS.md. Each phase appends a hand-off section below.

## Phase 2 hand-off (2026-12-20)
- Deleted merged branches: claude/project-completion-install-37a292, claude/relaxed-cannon-jxd00n, privrepomap-v0.2.
- grep-ast decision (Fable): keep grep-ast 0.9.0 behind `_grep_ast.py` shim; ast-grep is a possible follow-up spike only if GDScript works via dynamic languages.
- Golden check: 17/17 repos identical in index, queries, `map` and search; only classic-map tie order changed (fixed a PYTHONHASHSEED nondeterminism). See BENCHMARKS.md.
- After merging, run `uv tool install --reinstall --python 3.13 .` and `privrepomap setup` (grammar cache is per pack version).

## Phase 3+4 — Sonnet and Codex review of merged v0.4.0 (2026-12-20, Opus 5.5)
- Input: Bill: "yes, run the Sonnet and Codex reviews 2 rounds" (after PR #6 was merged).
- Reviewed review-base-v030 (bf27d6c) .. HEAD; Sonnet and Codex ran in parallel each round.
- Round 1: 13 found (Codex 5, Sonnet 8), 11 confirmed and fixed, 1 rejected, 1 platform limit guarded. .ai/review/round-1-verdicts.md
- Round 2: 10 found (Codex 4, Sonnet 6), 9 confirmed and fixed, 1 rejected. .ai/review/round-2-verdicts.md
- No third round: round 2 fixes were confined to bench tooling and the setup guard.
- Tests: 225 passed; ruff clean.
- Open: Intel Macs / glibc < 2.38 are unsupported by tree-sitter-language-pack 2.2 (upstream wheels).
- Next: merge the review-fix PR (Bill approves), reinstall with `uv tool install --reinstall --python 3.13 .`.

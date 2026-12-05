# Plan: privrepomap v0.2 — Claude-first, Swift + Godot, millisecond search

Date: 2026-12-04. Status: phases 1–5 and 7 implemented. Phase 6 (corpus tests) was run by hand via bench/ and the sibling-repo install; there is no automated PRIVREPOMAP_CORPUS test yet.

## Baseline (before)

Measured on this Mac against the sibling repos in /Users/wthomps/source2026.
Full numbers: `BENCHMARKS.md`.

- Every query rebuilt the defs/refs graph: 0.6–2.5 s per map vs 10–40 ms for `rg`.
- `import privrepomap.cli` cost ~116 ms (82 ms networkx) before any work.
- No persistent symbol index, no call edges, no CLI search (MCP only), no Claude hooks.
- Swift: struct/enum/actor were all "class"; no extensions, no inheritance edges.

Reference point: gortex (zzet/gortex) — persistent SQLite graph, callers/callees,
implementations, impact, "editing context". We borrow ideas, not code: no daemon,
no embeddings, no 100-tool surface.

## Decisions

1. MCP stays as a thin wrapper; the CLI is primary.
2. No daemon. Lazy imports + SQLite keep a fresh process fast.
3. Languages fully supported/documented: Swift, GDScript (+ Godot scenes/resources),
   Python, JavaScript. Bash deferred.
4. Hooks installed per project (`.claude/settings.json`), written to fail soft when
   privrepomap is not on PATH.

## Phases

1. **Persistent index** (`index.py`): SQLite at `<repo>/.privrepomap/index.db`
   (gitignored). Tables: files, symbols (name, kind, line, end_line, container,
   signature), refs (name, kind, line, enclosing scope, source line). Incremental by
   mtime+size; query-file hash invalidates. Search path imports no tree-sitter /
   networkx / grep_ast / fastmcp.
2. **Language depth**: Swift struct/enum/actor/extension/protocol kinds, inheritance &
   conformance edges, calls with enclosing scope. GDScript extends, signals,
   emit/connect edges, preload/load, autoloads, nested project.godot.
3. **CLI**: `privrepomap find|refs|callers|callees|impls|outline|context|impact|index|map`
   (+ `prm` short alias). Text by default, `--json`. All output redacted.
4. **Claude Code**: `privrepomap claude-install` writes SessionStart (refresh + small map)
   and PostToolUse (reindex edited files) hooks, a Skill, and a `.gitignore` entry.
5. **Benchmarks** (`bench/run_bench.py` → `BENCHMARKS.md`): rg, /usr/bin/grep,
   privrepomap before (HEAD worktree) and after; p50/p95 per repo.
6. **Corpus tests** (`PRIVREPOMAP_CORPUS`-gated) against sibling repos.
7. **SUPPORTS.md** per language under `docs/languages/<lang>/`, checked by fixture tests.

## Invariants kept

Zero network, zero telemetry; secrets never read; output redacted; index local and gitignored.

# Changelog

All notable changes to privrepomap. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

Fixes from the Sonnet and Codex reviews of 0.4.0 (two rounds each).

### Fixed
- Concurrent `repo_map` calls in the MCP server shared one tree-sitter parser and could
  return different maps for the same request; parsing is now serialized.
- `privrepomap-mcp` switches fastmcp's update check, banner and telemetry off on the live
  settings object too (a host that imported fastmcp first kept them on), and ignores a
  `.env` in the working directory.
- `plugins/reapermap/bin/setup` stops early, with a clear message, on hosts the 2.2 pack has
  no wheel for (Intel Macs, macOS before 15, glibc before 2.38, musl).
- `bench/golden.py`: never force-removes worktrees; refuses captures with missing grammars
  or no files; redacts captures; counts duplicate rows; fails on missing captures.

### Changed
- fastmcp is capped below 5 (the opt-outs use 4.x setting names).
- README lists the supported platforms.

## [0.4.0] - 2026-12-20

Moves to tree-sitter-language-pack 2.x. What privrepomap finds is unchanged: a golden
before/after capture over 17 local repos (Python, Swift, JavaScript, GDScript, C, C++)
gave identical files, symbols, references and query results (`bench/golden.py`).

### Changed
- Requires `tree-sitter-language-pack>=2.2,<3`. Grammars load through a per-thread
  `Pack.language_cache_only` (the pack's `Pack` cannot cross threads); packs without
  `Pack` are refused rather than allowed to download.
- The grammar cache is versioned per pack release, so run `privrepomap setup` once after
  upgrading. `privrepomap setup --check` now says when grammars exist only for another
  pack version.
- `grep-ast` is pinned to 0.9.0 and imported through `privrepomap._grep_ast`, which gives
  it the cache-only `get_parser`/`get_language` that pack 2.x no longer exports.
- Floors raised: `fastmcp>=4.2`, `tree-sitter>=0.25`. Lock refreshed (fastmcp 4.2.10,
  networkx 3.7, mcp 2.4.0, ...).

### Fixed
- **Network:** `privrepomap-mcp` let fastmcp's startup banner check pypi.org for a newer
  fastmcp (cached 12 h). That broke the zero-network invariant, and the offline CI smoke
  test (which never ran, see below) would have caught it. The server now forces
  `FASTMCP_CHECK_FOR_UPDATES=off`, `FASTMCP_TELEMETRY_MODE=off` and runs without the banner.
- CI: the `wheel` and `uv-tool` jobs used `${{ runner.temp }}` in job-level `env`, which
  GitHub rejects, so every workflow run since v0.3.0 failed before starting.
- The classic map (`privrepomap <dir>`, MCP `repo_map`) could order files with tied ranks
  differently from run to run (it iterated a set, so the order followed
  `PYTHONHASHSEED`). Files are now visited in sorted order.

### Added
- `bench/golden.py`: capture the full index, navigation queries, both maps and
  `search_identifiers` for a set of repos with a given install, and diff two captures.

## [0.3.0] - 2026-12-05

Installable without a hand-made virtual environment.

### Added
- `uv tool install --python 3.13 git+https://github.com/eSpecialized/reapermap` is the
  supported install. It exposes `privrepomap`, `privrepomap-mcp` and
  `privrepomap-fetch-grammars` on `PATH`.
- `privrepomap setup`: one-time grammar download (the six verified languages by default,
  `--all-grammars`, `--no-grammars`), optional MCP registration with `--claude`
  (`claude mcp add --scope user`) and `--codex` (`codex mcp add`) using an absolute
  `privrepomap-mcp` path, `--dry-run`, and an offline `--check` doctor.
- Claude Code plugin `claude-plugins/privrepomap` (SessionStart and PostToolUse hooks, the
  navigation skill, the MCP server) and a repo-root marketplace `reapermap`:
  `claude plugin marketplace add eSpecialized/reapermap`, then
  `claude plugin install privrepomap@reapermap`.
- `--plugin` mode for `privrepomap hook session-start|post-edit`: both stay silent in a repo
  whose `.claude/settings.json` or `settings.local.json` already runs the `claude-install`
  hooks, and session-start only builds an index in a Git checkout or an already-indexed
  directory (opening Claude Code in `~` does not scan it).
- `CHANGELOG.md`, package metadata (readme, authors, URLs, classifiers), committed `uv.lock`,
  and a CI job that installs with `uv tool install` and queries with networking disabled.

### Changed
- Codex plugin `bin/setup` installs from the source checkout by default, uses uv when it is
  on `PATH` (falling back to `python3 -m venv` + pip), and keeps the hash-locked
  dependencies. The `wheel.sha256` release download is used only when the pin exists.
- The godot-lsp plugin moved to the `reapermap` marketplace at the repo root
  (`claude plugin install godot-lsp@reapermap`); the old `privrepomap-local` marketplace
  under `claude-plugins/` is gone.
- The Claude skill now lists C and C++; the `claude-install` PATH hint points at `uv tool`.
- Docs: uv-based install and development commands throughout; outdated v0.1 plans and
  reviews (`context/`, `MAP.md`, `INSTRUCTIONS.md`) removed; research notes moved to
  `docs/research/`; SECURITY.md describes the SQLite index and plugin setup.

### Fixed
- `scripts/smoke-wheel.py` imported a constant removed from `privrepomap.codex` and tested
  the old scanning startup hook; it now checks the index-only startup behaviour.

## [0.2.1] - 2026-12-05

### Added
- Codex desktop plugin `plugins/reapermap` (skill, MCP server, SessionStart hook, checkout
  binding) with hash-locked setup.
- C and C++ support: richer tags queries, `.h` language sniffing, `#include` links and
  language-family resolution (Swift to C interop).
- CI release job that publishes the tested wheel and a coverage workbook on `v*` tags.

## [0.2.0] - 2026-12-04

### Added
- Persistent SQLite symbol index (`.privrepomap/index.db`) and fast navigation commands:
  `find`, `refs`, `callers`, `callees`, `impls`, `outline`, `context`, `impact`.
- Claude Code hooks and skill via `privrepomap claude-install`.
- Godot/GDScript support and the godot-lsp Claude Code plugin.

## [0.1.0] - 2026-05-31

### Added
- Offline token-budgeted repository map (tree-sitter tags + pure-Python PageRank), CLI and
  stdio MCP server (`repo_map`, `search_identifiers`), secret-file filtering and output
  redaction.

Contributors: William R Thompson, with AI contributors Claude Opus 5.5 (Anthropic) and
ChatGPT 6.2 Sol (OpenAI).


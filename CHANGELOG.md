# Changelog

All notable changes to privrepomap. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow
[Semantic Versioning](https://semver.org/).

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


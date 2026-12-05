# Copilot instructions for privrepomap

See `CLAUDE.md` for architecture and conventions; this is the short version.

## Commands

- Dev setup: `uv sync --extra dev`
- Tests: `uv run pytest -q` (one file: `uv run pytest -q tests/test_repomap.py`)
- Lint: `uv run ruff check src tests scripts`
- Install the tool: `uv tool install --python 3.13 .` (add `--editable` for development)

## Console scripts

- `privrepomap`: CLI (map, navigation subcommands, `setup`, `claude-install`)
- `privrepomap-mcp`: stdio MCP server (`repo_map`, `search_identifiers`)
- `privrepomap-fetch-grammars`: downloads tree-sitter grammars

## Invariant

Zero network access and zero telemetry at map/query time. Grammar download
(`privrepomap-fetch-grammars` or `privrepomap setup`) is the only networked path.
Never call tree-sitter-language-pack's `get_language`/`get_parser` directly; use
`grammars.load_language()`. Read files only through `filescan.read_text`, pass all
output through `redact`, and keep stdout clean in MCP code (log to stderr).

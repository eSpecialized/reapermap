# privrepomap

[![CI](https://github.com/eSpecialized/reapermap/actions/workflows/ci.yml/badge.svg)](https://github.com/eSpecialized/reapermap/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)
[![License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Ruff](https://img.shields.io/badge/lint-ruff-46a2f1.svg)](https://docs.astral.sh/ruff/)
[![pytest](https://img.shields.io/badge/tests-pytest-0a9edc.svg)](https://docs.pytest.org/)
[![MCP](https://img.shields.io/badge/MCP-server-6f42c1.svg)](https://modelcontextprotocol.io/)
[![Offline](https://img.shields.io/badge/privacy-offline%20first-brightgreen.svg)](#privacy-guarantees)

A **private, offline, structural** repository mapper. It produces a
token-budgeted map of a codebase — function/class signatures and the most
relevant files — using tree-sitter parsing and PageRank ranking. It ships as
a **CLI** and an **MCP server**, and is designed as an offline replacement for
cloud `semantic_search`.

This is a clean-room reimplementation inspired by the design of
[RepoMapper](https://github.com/pdavis68/RepoMapper) and
[Aider](https://github.com/Aider-AI/aider)'s repo map. See [NOTICE](NOTICE).

## Dependencies

tree sitter language pack from
    https://github.com/kreuzberg-dev/tree-sitter-language-pack

## Privacy guarantees

- **Strictly offline.** No network calls. Token counting is done with a local
  estimator (`tiktoken` is intentionally *not* a dependency). A test suite
  monkeypatches `socket` to prove zero network access.
- **No telemetry, no cloud sync, no embeddings.** Structural search only.
- **`.gitignore`-aware.** Scanning respects `.gitignore` via `pathspec`.
- **Secret files skipped.** `.env`, `*.pem`, `*.key`, `id_rsa*`,
  `credentials*`, etc. are never read or indexed (`.env.example` is allowed).
- **Output redaction.** All rendered output is passed through regex redaction
  for AWS/GitHub/Slack/Google/Stripe/OpenAI keys, JWTs, bearer tokens, PEM
  private keys, and generic `key=secret` assignments.
- **Grammars load from the local cache only.** `tree-sitter-language-pack` 1.x
  downloads grammars on first use from native code (which a `socket` patch
  cannot see). privrepomap never calls that path at map time: install the
  grammars once with `privrepomap-fetch-grammars`, the only command that uses
  the network. A grammar that is not installed is skipped with a warning.
- **Local, gitignored cache.** Tag cache lives in
  `.repomap.tags.cache.v3/` and is gitignored.

## Install

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e .

# One-time, explicit grammar install (the only step that uses the network).
privrepomap-fetch-grammars                  # every language with a tags query
privrepomap-fetch-grammars gdscript swift   # or just the ones you need
privrepomap-fetch-grammars --list           # what is installed
```

## Godot projects

`.gd` files are parsed with a GDScript tags query: `class_name`, inner classes,
functions, signals, consts, enums, and member `var`s (`@export`/`@onready`
included; function locals are not). Godot wiring that no single file shows is
added by `godot.py`, for any file under a directory with `project.godot`:

- **Autoloads**: `Game="*res://scripts/game.gd"` makes `Game.now()` link to `game.gd`.
- **Resource paths**: `preload("res://...")`, `load(...)`, `extends "res://..."`
  and other `"res://..."` literals link to the file.
- **Scenes** (`.tscn`/`.tres`): `ext_resource` scripts and `[connection]`
  signal/handler names become references, so scenes count as callers.

`.godot/`, `*.import` and `*.uid` are skipped; `export_credentials.cfg` is
treated as a secret file. `search_identifiers` takes a `res://` path as a query
to find a file by its Godot path.

## CLI usage

```bash
# Map the current directory (8192-token budget by default)
privrepomap .

# Map src/ with a smaller budget
privrepomap src/ --map-tokens 2048

# Boost the file you're working on, map the rest as context
privrepomap . --chat-files src/app/main.py --mentioned-idents handleClick

# Use the slightly more accurate (but slower) offline token estimator
privrepomap . --token-strategy pygments
```

Key flags: `--root`, `--map-tokens`, `--chat-files`, `--other-files`,
`--mentioned-files`, `--mentioned-idents`, `--include-glob`, `--exclude-glob`,
`--source-only`, `--exclude-unranked`, `--force-refresh`, `--verbose`.

## MCP server

Run over stdio:

```bash
privrepomap-mcp
```

VS Code `mcp.json` snippet:

```json
{
  "servers": {
    "privrepomap": {
      "type": "stdio",
      "command": "/absolute/path/to/.venv/bin/privrepomap-mcp",
      "env": {
        "DO_NOT_TRACK": "1",
        "FASTMCP_DISABLE_TELEMETRY": "1"
      }
    }
  }
}
```

Tools exposed:

- `repo_map(project_root, chat_files?, other_files?, token_limit?, …)` —
  returns `{ "map": str, "report": {...} }`.
- `search_identifiers(project_root, query, …)` — returns `{ "results": [...] }`.

## Tests

```bash
pip install -e ".[test]"
pytest -q
```

The `tests/test_offline.py` suite blocks `socket` to verify the engine makes
no network calls.

## Linting

```bash
pip install -e ".[lint]"
ruff check src tests
```

## Badges

Badges are a quick project status summary. Use them for facts that a reader can
verify or that this repository actively maintains: CI health, supported Python
versions, license, test and lint tooling, MCP support, and the offline/privacy
promise.

The CI badge is backed by `.github/workflows/ci.yml`, so it reflects a real
build. Static badges such as Python, license, Ruff, pytest, MCP, and offline
first should be updated whenever the corresponding project metadata or behavior
changes. Avoid badges for services that are not configured, stale quality claims,
or package registries where the project is not published.

## Project docs

- [MAP.md](MAP.md) — source map, module inventory, execution flow, and tests map.
- [SECURITY.md](SECURITY.md) — practical security notes, mitigations, limitations, and safe-use guidance.

## License

MIT. See [LICENSE](LICENSE) and [NOTICE](NOTICE).

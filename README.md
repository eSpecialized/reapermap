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

- **Offline after setup.** Maps and lookups make no network calls. Token counting uses a local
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
  the network. A grammar that is not installed is skipped and reported in verbose CLI
  output or MCP results.
- **Local, gitignored index.** The symbol index lives in `.privrepomap/index.db`
  (SQLite, stdlib). The directory carries its own `*` `.gitignore`, and
  `claude-install` also adds it to the repo's `.gitignore`. Map tag caching is
  in memory so opening a checkout never deserializes repository supplied data.

## Install

The [releases page](https://github.com/eSpecialized/reapermap/releases) provides
the wheel when a tagged release passes CI. See [wheel setup](docs/release-install.md)
for a Python 3.11+ environment and explicit grammar provisioning. For development
from this checkout:

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e .

# One-time, explicit grammar install (the only step that uses the network).
privrepomap-fetch-grammars                  # every language with a tags query
privrepomap-fetch-grammars gdscript swift   # or just the ones you need
privrepomap-fetch-grammars --list           # what is installed
```

## Code navigation (fast, CLI-first)

A persistent SQLite index makes symbol queries a fresh process plus one SQL query.
Typical warm latency is 20–60 ms on the Godot/Swift repos in [BENCHMARKS.md](BENCHMARKS.md),
compared with 340–800 ms for v0.1's search and 6–150 ms for `rg`/`grep`. The difference
from rg is that results are exact definitions and references, with no matches from
comments, strings or assets.

```bash
privrepomap find Player                 # definitions (substring; --exact, --kind class,struct)
privrepomap refs take_damage            # every reference (--kind call,type,inherits,emit,connect,load)
privrepomap callers died                # call / signal emit / connect sites + enclosing function
privrepomap callees Player._ready       # what it calls, resolved to file:line
privrepomap impls Drawable              # subclasses, protocol conformers, Godot extends, extensions
privrepomap outline actors/player.gd    # definitions in one file
privrepomap context Player.take_damage  # source + members + callers + callees
privrepomap impact actors/fx.gd         # files likely affected by a change
privrepomap refs res://actors/fx.gd     # every scene/script that loads a file
privrepomap map --map-tokens 2048       # PageRank map, fed from the index
privrepomap index [--rebuild] | stats   # build/inspect the index
```

Every command takes `--json` and `--root`. The index refreshes itself on each
query: it stats known files and directories, re-parses only what changed, and
does a full rescan only when a directory or `.gitignore` changes.

### Verified language fixtures

<!-- fixture-support:start -->
| Language | Fixture checks |
| --- | --- |
| C | [Verified kinds](docs/languages/c/SUPPORTS.md) |
| C++ | [Verified kinds](docs/languages/cpp/SUPPORTS.md) |
| Godot / GDScript | [Verified kinds](docs/languages/gdscript/SUPPORTS.md) |
| JavaScript | [Verified kinds](docs/languages/javascript/SUPPORTS.md) |
| Python | [Verified kinds](docs/languages/python/SUPPORTS.md) |
| Swift | [Verified kinds](docs/languages/swift/SUPPORTS.md) |
<!-- fixture-support:end -->

The tests index each language fixture and check that it produces the documented
symbol and reference kinds. Several feature claims can share a kind. See
[SUPPORTS.md](SUPPORTS.md) for scope and limitations.

Download the `reapermap-coverage` artifact from a successful
[CI run](https://github.com/eSpecialized/reapermap/actions/workflows/ci.yml).
The workbook records the tested commit and the Python engine's statement and branch coverage.
It is also attached to tagged releases.

## Codex desktop plugin

From this checkout, provision the pinned wheel and all six fixture grammars
with Python 3.11 or newer. This setup uses the network once.

```sh
/bin/sh plugins/reapermap/bin/setup
```

Before a release is available, install the `build` package, run
`python -m build --wheel`, and pass the wheel path to `bin/setup`. The runtime lives under
`${XDG_DATA_HOME:-$HOME/.local/share}/reapermap/venv` by default.

Open the Plugins directory in Codex and install **Reapermap** from
**reapermap-local**. You can also install it from a terminal at the checkout root.

```sh
codex plugin marketplace add .
codex plugin add reapermap@reapermap-local
```

Codex starts plugin MCP servers in their package directory. To choose which
checkout Reapermap can read, run the launcher while inside that checkout.

```sh
plugin_dir="$PWD/plugins/reapermap"   # set this from the Reapermap source checkout
cd /path/to/your/git/checkout
"$plugin_dir/bin/reapermap" bind
```

Open a Codex chat in the bound checkout. Use the `repo-navigation` skill for
indexed CLI commands, `repo_map` for an overview, and `search_identifiers` for
ranked definitions and references. Pass the checkout's absolute root as
`project_root`. A local runtime has one binding shared across Codex chats.
Rebinding takes effect on the next MCP request, including requests from
existing chats. Chats in the previous checkout can still use the indexed CLI.

For a compact map when a chat starts, review and trust Reapermap's
`SessionStart` hook under **Settings → Hooks**. It reads the existing
`.privrepomap/index.db` of the bound checkout (no scan), so it stays fast on large
repos; run any indexed CLI query once to build the index. If the read exceeds its
3.5-second budget, the hook says so. Use `repo_map` on demand for a full map.

Setup installs dependencies from the hash-locked `plugins/reapermap/requirements.lock`
and verifies the downloaded wheel against `plugins/reapermap/wheel.sha256`
(written by `scripts/pin-wheel.sh <wheel>` when cutting a release).

## Claude Code integration (hooks + skill)

```bash
ln -s "$PWD/.venv/bin/privrepomap" ~/.local/bin/   # put it on PATH for hooks
privrepomap claude-install --root /path/to/repo    # --dry-run to preview
```

This merges two hooks into `<repo>/.claude/settings.json`, keeping any
existing settings:

- **SessionStart:** refreshes the index and injects a compact orientation (most
  central files, key symbols and the command cheat-sheet) as context.
- **PostToolUse** (`Edit|Write|MultiEdit|NotebookEdit`): re-indexes only the edited file.

It also writes the `.claude/skills/privrepomap/SKILL.md` skill, which tells Claude when
to use which command and when plain `rg` is better. It adds `.privrepomap/` to the
repo's `.gitignore` and builds the index. The hook commands are guarded with
`command -v privrepomap … || true`, so a teammate without privrepomap installed
sees nothing.

LSP (optional, separate from privrepomap): Swift uses the official
`swift-lsp` plugin (`sourcekit-lsp`). For GDScript,
[`claude-plugins/godot-lsp`](claude-plugins/godot-lsp/README.md) bridges Claude
Code to the Godot editor's language server.

## Benchmarks

`python bench/run_bench.py run --corpus <dir> --before-src <old src> --after --out …`
times rg, `/usr/bin/grep`, the previous version and this one as fresh processes.
Results: [BENCHMARKS.md](BENCHMARKS.md).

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

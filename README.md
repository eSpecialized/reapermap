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
- **Grammars load from the local cache only.** `tree-sitter-language-pack` 2.x
  downloads grammars on first use from native code (which a `socket` patch
  cannot see). privrepomap never calls that path at map time: install the
  grammars once with `privrepomap setup` (or `privrepomap-fetch-grammars`), the only
  commands that use the network. A grammar that is not installed is skipped and reported in verbose CLI
  output or MCP results.
- **Local, gitignored index.** The symbol index lives in `.privrepomap/index.db`
  (SQLite, stdlib). The directory carries its own `*` `.gitignore`, and
  `claude-install` also adds it to the repo's `.gitignore`. Map tag caching is
  in memory so opening a checkout never deserializes repository supplied data.

## Install

Requires [uv](https://docs.astral.sh/uv/). It installs the tool into its own
environment and can fetch Python 3.13 itself, so there is no venv to manage.

Supported platforms are those with a tree-sitter-language-pack 2.2 wheel: macOS on Apple
silicon (macOS 15+), Linux with glibc 2.38+ (e.g. Ubuntu 24.04, Debian 13) on x86_64 or arm64,
and Windows. Intel Macs and older Linux (Ubuntu 22.04, Debian 12) are not supported.

```bash
uv tool install --python 3.13 git+https://github.com/eSpecialized/reapermap
# or, from a checkout: uv tool install --python 3.13 .   (add --editable for development)

privrepomap setup            # one time: download grammars (the only networked step)
privrepomap setup --check    # offline doctor: version, PATH, installed/missing grammars

uv tool upgrade privrepomap
uv tool uninstall privrepomap
uv tool update-shell         # if privrepomap is not on PATH
```

`privrepomap setup` installs the six verified grammars (python swift javascript gdscript c
cpp) by default. Pass language names to choose, `--all-grammars` for every language with
a tags query, or `--no-grammars` to skip. `privrepomap-fetch-grammars --list` shows what
is installed. Wheel installs from releases: see [docs/release-install.md](docs/release-install.md).

### Claude Code

Plugin (user-wide, recommended):

```bash
claude plugin marketplace add eSpecialized/reapermap
claude plugin install privrepomap@reapermap
```

MCP server only: `privrepomap setup --claude` (runs `claude mcp add --scope user`).
See [Claude Code integration](#claude-code-integration) for the options.

### Codex

Plugin: see [Codex desktop plugin](#codex-desktop-plugin). MCP server only:
`privrepomap setup --codex` (runs `codex mcp add privrepomap`).

### VS Code and other MCP hosts

The server is `privrepomap-mcp`, a stdio command (use its absolute path if the host does
not inherit your PATH; `which privrepomap-mcp`). VS Code `.vscode/mcp.json`, or your user
`mcp.json` (Command Palette: **MCP: Open User Configuration**) for all workspaces:

```json
{
  "servers": {
    "privrepomap": {
      "type": "stdio",
      "command": "privrepomap-mcp",
      "env": {
        "DO_NOT_TRACK": "1",
        "FASTMCP_DISABLE_TELEMETRY": "1"
      }
    }
  }
}
```

Start it from **MCP: List Servers**. A clean start prints nothing: stdout is the protocol
channel and errors go to stderr.

### Development

```bash
uv sync --extra dev
uv run pytest -q
uv run ruff check src tests scripts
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

From this checkout, install the runtime and all six fixture grammars with uv or
Python 3.11+. This setup uses the network once.

```sh
/bin/sh plugins/reapermap/bin/setup
```

Setup installs from the source checkout by default (uv if present, otherwise a
`python3` venv) with hash-locked dependencies. `REAPERMAP_UV=none` forces the
`python3` path; passing a wheel path installs that wheel instead. The runtime lives under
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

Dependencies come from the hash-locked `plugins/reapermap/requirements.lock`.
`plugins/reapermap/wheel.sha256` is release-only: when a release pins a wheel
(written by `scripts/pin-wheel.sh <wheel>`), setup can install and verify that wheel
instead of the checkout.

An MCP-only alternative is `privrepomap setup --codex`.

## Claude Code integration

Pick one:

- **Plugin (user-wide):** `claude plugin marketplace add eSpecialized/reapermap` then
  `claude plugin install privrepomap@reapermap`. Provides the hooks, the skill and the MCP
  server (`privrepomap-mcp` from PATH) in every Git checkout (folders that are not a checkout
  are not indexed). Its hooks stay silent in a repo that already has `claude-install` hooks.
- **`claude-install` (per repo, committed for a team):**
  `privrepomap claude-install --root /path/to/repo` (`--dry-run` to preview).
- **`privrepomap setup --claude`:** registers only the MCP server, no hooks or skill. Do not
  combine it with the plugin, which already provides the server.

`claude-install` merges two hooks into `<repo>/.claude/settings.json`, keeping any
existing settings:

- **SessionStart:** refreshes the index and injects a compact orientation (most
  central files, key symbols and the command cheat-sheet) as context.
- **PostToolUse** (`Edit|Write|MultiEdit|NotebookEdit`): re-indexes only the edited file.

It also writes the `.claude/skills/privrepomap/SKILL.md` skill, which tells Claude when
to use which command and when plain `rg` is better. It adds `.privrepomap/` to the
repo's `.gitignore` and builds the index. The hook commands are guarded with
`command -v privrepomap … || true`, so a teammate without privrepomap installed
sees nothing. Install the tool with `uv tool install` so `privrepomap` is on PATH.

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

Run over stdio with `privrepomap-mcp`. Host configuration (including a VS Code
snippet) is under [Install](#vs-code-and-other-mcp-hosts).

Tools exposed:

- `repo_map(project_root, chat_files?, other_files?, token_limit?, …)` —
  returns `{ "map": str, "report": {...} }`.
- `search_identifiers(project_root, query, …)` — returns `{ "results": [...] }`.

## Tests

```bash
uv run pytest -q
```

The `tests/test_offline.py` suite blocks `socket` to verify the engine makes
no network calls.

## Linting

```bash
uv run ruff check src tests scripts
```

## Project docs

- [CHANGELOG.md](CHANGELOG.md)
- [SECURITY.md](SECURITY.md): security notes, mitigations, limitations, safe use
- [SUPPORTS.md](SUPPORTS.md): language support
- [docs/research/](docs/research/): research notes behind packaging decisions

## Credits

Project owner: William R Thompson ([eSpecialized](https://github.com/eSpecialized)). AI contributors: Claude Opus 5.5 (Anthropic) and
ChatGPT 6.2 Sol (OpenAI). Design inspired by RepoMapper and Aider (see [NOTICE](NOTICE)).

## License

MIT. See [LICENSE](LICENSE) and [NOTICE](NOTICE).

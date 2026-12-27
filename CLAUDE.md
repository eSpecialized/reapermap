# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

`privrepomap` is a **private, offline, structural** repository mapper: it produces a
token-budgeted map of a codebase (function/class signatures + most relevant files)
using tree-sitter parsing and PageRank ranking. It ships as a CLI (`privrepomap`) and
an MCP server (`privrepomap-mcp`), and is intended as an offline replacement for cloud
`semantic_search`. Clean-room reimplementation inspired by RepoMapper and Aider's repo
map (see `NOTICE`).

The package name is `privrepomap`; the repo directory is `reapermap`.

v0.2 adds a persistent SQLite symbol index with fast CLI navigation (`find`, `refs`, `callers`,
`callees`, `impls`, `outline`, `context`, `impact`) and Claude Code hooks plus a skill
(`privrepomap claude-install`). The CLI is the primary interface; MCP is secondary.

## Commands

```bash
# Dev setup (uv manages the venv)
uv sync --extra dev

# Install the tool for real use (no venv to manage; --editable for development)
uv tool install --python 3.13 .
privrepomap setup                          # once: grammars (python swift javascript gdscript c cpp); the only networked step
privrepomap setup --claude                 # also: claude mcp add --scope user ... (--codex for Codex; --dry-run to preview)
privrepomap setup --check                  # offline doctor: version, PATH, grammars, cache dir

# Run CLI
privrepomap .                              # map cwd, 8192-token budget
privrepomap src/ --map-tokens 2048
privrepomap . --chat-files src/app/main.py --mentioned-idents handleClick

# Fast navigation (persistent index in .privrepomap/, ~20-60 ms per query)
privrepomap find Player ; privrepomap callers died ; privrepomap impls Drawable
privrepomap context Player.take_damage ; privrepomap impact path/to/file.gd
privrepomap claude-install --root /path/to/repo   # hooks + skill + .gitignore

# Benchmarks vs rg/grep/previous version (see BENCHMARKS.md)
python bench/run_bench.py run --corpus ~/source2026 --before-src <old>/src --after --out bench/results/after.json

# Run MCP server (stdio)
privrepomap-mcp

# Tests and lint
uv run pytest -q
uv run pytest tests/test_repomap.py -q     # single file
uv run pytest tests/test_offline.py::test_map_generation_offline   # single test
uv run ruff check src tests scripts
```

There is no build step; this is a pure-Python `setuptools` package.

## The hard privacy constraint

**The core invariant is: zero network access, zero telemetry.** Every design choice
flows from this, and it is enforced by `tests/test_offline.py`, which monkeypatches
`socket` so any connection attempt fails the suite. When changing dependencies or
adding code, do not introduce anything that touches the network at import or runtime.

Concrete consequences to preserve:
- **Grammars are cache-only at map time.** `tree-sitter-language-pack` 2.x downloads
  grammars from *native* code on first use, which the `socket` monkeypatch cannot see.
  All grammar loads go through `grammars.load_language()` (a per-thread `Pack`'s
  `language_cache_only`; `Pack` is pyo3-unsendable, so never share one across threads).
  Never call `tslp.get_language`, `Pack.language`/`parser`/`download` directly. The grammar
  cache is versioned per pack release, so a pack upgrade needs `privrepomap setup` again.
- **grep-ast goes through `_grep_ast.py`.** grep-ast 0.9.0 (pinned) imports
  `get_parser` from the pack, which 2.x removed; `_grep_ast.py` points the pack's
  `get_parser`/`get_language` at the cache-only loader before grep_ast is first
  imported. Import `TreeContext`, `filename_to_lang` and `PARSERS` from there, never from
  `grep_ast` directly. `privrepomap-fetch-grammars` and `privrepomap setup` are the only networked paths
  (grammar fetch); CI runs the fetch before the tests.
- **No `tiktoken`.** Token counting is a local estimate in `tokenizer.py` (heuristic
  ~4 chars/token, or a Pygments-lexer count). `tiktoken` downloads its vocab on first
  use, so it is intentionally excluded from `pyproject.toml`.
- **Telemetry env vars are set before importing FastMCP** in `server.py`
  (`FASTMCP_CHECK_FOR_UPDATES=off`, `FASTMCP_SHOW_SERVER_BANNER=false`,
  `FASTMCP_TELEMETRY_MODE=off`, `FASTMCP_DISABLE_TELEMETRY`, `DO_NOT_TRACK`,
  `ANONYMIZED_TELEMETRY`), forced rather than defaulted, and `mcp.run(show_banner=False)`:
  fastmcp's banner otherwise checks pypi.org for a newer release. Keep that
  ordering — they must be set prior to the `from fastmcp import ...` line.
- **Secrets are handled at three layers** (defense in depth): `filescan.py` refuses to
  read secret files (`.env`, `*.pem`, `id_rsa*`, `credentials*`, …) even when requested
  directly; output is run through regex redaction in `redact.py` before leaving the
  process; and the index stays local and gitignored.

## Architecture / data flow

The map is built by a pipeline; `repomap.py` (`RepoMap`) is the orchestrator and the
file to read first.

1. **`filescan.py`** — walks the repo, returns scannable source files. Applies
   `.gitignore` (via `pathspec`), skip-dirs, secret-file rules, size cap
   (`MAX_FILE_BYTES`), and binary sniffing. `read_text()` is the single choke point for
   reading file content and re-enforces the secret/size guards.
2. **`scm.py`** — maps a language name to its bundled tree-sitter tags query (`.scm`)
   file under `src/privrepomap/queries/`. Queries live in two collections (`tree-sitter-language-pack`,
   then `tree-sitter-languages`); the env var `PRIVREPOMAP_QUERIES` overrides the
   location. To support a new language you add its entry to `SCM_FILES` **and** ship the
   `.scm` file. Then install its grammar locally with `privrepomap-fetch-grammars <lang>`.
2b. **`godot.py`** — for files under a `project.godot`, adds tags tree-sitter cannot
   see: each file *defines* its `res://` path, an autoloaded script *defines* its
   autoload name, `"res://..."` literals and `.tscn`/`.tres` `ext_resource`s
   *reference* paths, and scene `[connection]`s *reference* signal and method names.
   `res://` tags are graph-only: they are filtered out of the rendered map and out of
   `search_identifiers` unless the query is a `res://` path.
2c. **`langs.py`** — language detection (`detect_lang`: extra C++ suffixes, `.h` sniffed as C
   or C++ from its content), language *families* (a ref only resolves to a def in its own family,
   or Swift → C via `INTEROP`; used by index ranks, `query.py` and the map graph), and C/C++
   `#include` link tags (a file defines `include:` + its last 1-3 path components; `#include
   "dir/x.h"` references `include:dir/x.h`; graph-only like `res://`, see `is_link_name`).
   Stdlib-only at import time.
3. **`repomap.py` tag extraction** — `get_tags_raw()` parses each file with the pure
   `tree_sitter` `Parser` + `Query` API (NOT the language-pack's native parser, whose
   trees are incompatible with `tree_sitter.Query`) and emits `Tag(rel_fname, fname,
   line, name, kind)` where `kind` is `"def"` or `"ref"`. Parsers/queries are cached per
   language in `_PARSER_QUERY_CACHE`; per-file tags are cached in memory only (keyed by mtime).
   Never reintroduce an in-repo diskcache: it unpickles values, so a cloned repo could ship code.
   Persistent state lives in the SQLite index.
4. **`repomap.py` ranking** — `get_ranked_tags()` builds a `networkx.MultiDiGraph`
   where an edge goes from a file that *references* an identifier to a file that
   *defines* it, then ranks files with `compute_pagerank()` — a **pure-Python**
   power-iteration PageRank. (`networkx.pagerank` is *not* used: it routes through a
   SciPy/NumPy backend that is intentionally not a dependency, so calling it raised
   at runtime and silently collapsed ranks to flat. Do not reintroduce it.)
   `chat_files` seed the `personalization` vector; final per-tag scores are
   multiplied by boosts (`BOOST_CHAT`, `BOOST_MENTIONED_IDENT`,
   `BOOST_MENTIONED_FNAME`).
5. **`repomap.py` rendering + budgeting** — `to_tree()` renders ranked tags into source
   snippets via `grep_ast.TreeContext`. `get_ranked_tags_map_uncached()` **binary-searches
   the number of tags** to include so the rendered output fits `max_map_tokens`. Final
   output always passes through `redact()`.

### Persistent index (v0.2, the fast path)

The navigation subcommands bypass the map pipeline:

- **`entry.py`**: console entry point. It routes `find/refs/callers/...` to `query.py` *before*
  importing anything heavy. Keep `query.py`, `index.py`, `redact.py` and the package `__init__`
  (lazy `__getattr__`) free of networkx/grep_ast/tree_sitter/fastmcp imports at module
  level. `tests/test_index.py::test_entry_routes_subcommands_without_heavy_imports` enforces this.
- **`extract.py`**: richer extraction than `Tag`. Symbols carry kind (struct, protocol,
  signal, ...), span, container and signature. Refs carry kind (call, type, member, inherits,
  emit, connect, load, import), enclosing scope and the source line. Bump
  `EXTRACTOR_VERSION` when output changes; the index fingerprint (this version plus
  the bytes of every `.scm`) then forces a rebuild.
- **`index.py`**: SQLite at `<repo>/.privrepomap/index.db`. Freshness works without a walk:
  stat indexed files (re-parse changed ones) and watched dirs, `.gitignore` and
  `project.godot` (any change triggers a full rescan via `filescan.walk_indexable`). Stores
  per-file PageRank. `update_paths()` is the PostToolUse hook path.
- **`query.py`**: the subcommands. All output goes through `redact()`.
- **`claude.py`**: `hook session-start|post-edit` and `claude-install`. Hooks always exit 0.
  stdout is the hook protocol channel.
- **`docs/languages/<lang>/SUPPORTS.md`** is the spec. `tests/test_supports.py` parses its
  ✅ rows (`sym:<kind>` / `ref:<kind>`) and checks them against
  `tests/fixtures/languages/<lang>/`. Update both when changing a query.

- **`setupcmd.py`**: the `privrepomap setup` subcommand: grammar fetch, host MCP registration
  (`--claude` / `--codex`, shelling out to `claude mcp add` / `codex mcp add`; `--dry-run`
  prints only) and the offline `--check` doctor. Routed from `entry.py`; imports lazily.

Plugins (distribution, not part of the package):
- `claude-plugins/privrepomap` is the user-wide Claude Code plugin (hooks + skill + MCP server
  via `privrepomap-mcp` on PATH), listed with godot-lsp in the root `.claude-plugin/marketplace.json`
  (marketplace `reapermap`). Its SessionStart hook stays silent when the repo already has
  `claude-install` hooks. `claude-install` remains the per-repo, committable variant.
- `plugins/reapermap` is the Codex plugin; `bin/setup` installs from the checkout with the
  hash-locked `requirements.lock` for runtime deps (the checkout build's setuptools is not pinned) (release `wheel.sha256` pin is opt-in), and `bin/reapermap bind`
  binds one checkout (`codex.py`).

`claude-plugins/godot-lsp` is a separate Claude Code plugin (a stdio-to-TCP bridge to the Godot
editor's LSP on localhost). It is not part of the privrepomap package, and its localhost
socket is outside the package's zero-network invariant.

`tokenizer.py` and `importance.py` are leaf helpers (token estimation; conventional
"important file" detection, currently computed for parity but not yet used to bias
ranking). `cli.py` and `server.py` are the two front-ends — both construct a `RepoMap`
and call `get_repo_map()`; keep them behaviorally aligned when changing the public flow.

## MCP tools

`server.py` exposes two FastMCP tools over stdio. `project_root` must be an absolute
path; other file arguments are relative to it.
- `repo_map(project_root, chat_files?, other_files?, token_limit=8192, …)` → `{"map", "report"}`
- `search_identifiers(project_root, query, max_results=50, context_lines=2, …)` → `{"results": [...]}`

Both offload the blocking `RepoMap` work to `asyncio.to_thread`. stdout is the MCP
protocol channel, so all logging goes to stderr at ERROR level — never `print()` to
stdout from server code paths.

<!-- end-of-work:start (from source2026/installable-skills; edit there, then rerun install-end-of-work.sh) -->
## End of work

At the end of each chunk of work, before you report it done:

1. **Capture:** if anything visible changed, use the `frame-capture` skill (10 consecutive frames with the camera locked, plus one second of video).
2. **Review:** use the `fresh-review` skill. Each round is a new Opus subagent with fresh context. Skip it for docs-only edits.
   - **Code:** two rounds. Run a third if round 2 still finds something major. If round 3 does too, stop and bring it to Bill.
   - **Visual:** one or two rounds on the captures, for clear flaws only. Bill judges the art: get his criteria before the work and show him the result after it.
3. **Hand off:** use the `handoff` skill to rewrite `.ai/current-task.md`: next step, done, decided, remains, bugs, open questions.
4. **Open the PR as ready for review.** This applies to every PR, whichever model did the work, in local and cloud sessions:
   - Order: tests pass, visuals are checked, then the review rounds, then open the PR as ready. If a draft is already open, run `gh pr ready` after the last push.
   - Give each round its own commit, titled `Review round 1: ...`, `Review round 2: ...`, also when it found nothing. These commits on your own branch are approved.
   - Make the first line of the PR description the review result: `**Review:** 2 rounds, 3 major and 5 minor found, all fixed.` Say there if the last fixes were not reviewed again.
   - Keep it a draft only when a round has not run, a test fails or something major is left. Then start that first line with the reason: `**Draft:** round 2 has not run.`
   - Bill merges.

At the start of work, read `.ai/current-task.md` if it exists. Stricter review rules elsewhere in this repo still apply.
<!-- end-of-work:end -->

---
name: repo-navigation
description: Navigate Git checkouts using Reapermap's indexed definitions, references, callers, conformers, and change impact, or its MCP repository maps and identifier search. Use for questions about where code is defined, called, loaded, or connected.
---

# Reapermap repository navigation

Identify the active Git checkout with `git rev-parse --show-toplevel`. Run the CLI
from that checkout or pass its absolute path as `--root`. The plugin installs the
CLI at `"${REAPERMAP_RUNTIME:-${XDG_DATA_HOME:-$HOME/.local/share}/reapermap/venv}/bin/privrepomap"`.
Use that executable for the examples below, and pass checkout-relative file paths.
A `privrepomap` on `PATH` from `uv tool install` works the same for these CLI queries.
Add `--json` for structured output.

- `privrepomap find Player --exact` finds definitions. Qualify ambiguous names,
  such as `Player.take_damage`.
- `privrepomap refs take_damage` finds references. `privrepomap callers take_damage`
  finds call sites and their enclosing functions.
- `privrepomap refs res://actors/fx.gd` finds Godot scripts and scenes that load
  the resource. Use `callers` for signal emits and connections.
- `privrepomap impls Drawable` finds Swift protocol conformers, subclasses,
  and extensions.
- `privrepomap impact include/shape.hpp` or `privrepomap impact include/shapes.h`
  lists likely downstream changes through C/C++ includes and symbol references.
- `privrepomap outline path/to/file.py` and `privrepomap context Player.take_damage`
  narrow the results to a file or definition.

Use the Reapermap MCP tool `repo_map` for a structural overview with a small
`token_limit`, or `search_identifiers` for ranked identifier matches with source
context. Pass the absolute active checkout path as `project_root`.
If MCP says the checkout is unbound or a different checkout is bound, use the
CLI for the current checkout or have the user run the plugin's
`bin/reapermap bind` there to switch the MCP scope.

Use `rg` for literal text, comments, docs, configuration, and strings. If the
index has no match, check its grammar diagnostics and look for the text with
`rg`. Tell the user how to run the plugin's `bin/setup` if the runtime is absent.
For an additional grammar, give the corresponding `privrepomap-fetch-grammars`
command from the same runtime. Setup downloads dependencies explicitly.

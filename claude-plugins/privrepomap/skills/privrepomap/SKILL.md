---
name: privrepomap
description: Fast offline code navigation for this repo (Swift, GDScript/Godot, Python, JavaScript, C, C++). Use to find where a function/class/signal/protocol is defined, who calls or emits it, what it calls, what extends or conforms to it, or what a change would affect - instead of grep/rg for code symbols.
---

# privrepomap - code navigation

A local SQLite index of definitions and references (tree-sitter), refreshed
automatically (SessionStart hook + after every Edit/Write). Queries take tens of
milliseconds and return exact symbol hits with file:line, kind, and enclosing
function - no matches from comments, strings, .import/.uid sidecars or assets.

## When to use what

| Question | Command |
|---|---|
| Where is X defined? | privrepomap find X (add --exact, --kind class,struct,protocol,signal) |
| Who uses X? | privrepomap refs X |
| Who calls / emits / connects X? | privrepomap callers X |
| What does X call? | privrepomap callees X |
| What extends / conforms to / extends-in-Godot X? | privrepomap impls X |
| What is in this file? | privrepomap outline path/to/file |
| Everything needed before editing X | privrepomap context X |
| What might break if I change this file/symbol? | privrepomap impact path-or-name |
| Ranked overview of the repo | privrepomap map --map-tokens 2048 |

Qualify ambiguous names with their type: privrepomap context Player._ready.
Use --json when you want to post-process results.

## Godot specifics

- class_name, inner classes, func, signal, const, enum, member var/@export are definitions.
- extends Foo shows up in impls Foo; sig.emit() / emit_signal("sig") are emit refs;
  sig.connect(cb) and scene [connection]s are connect refs (callers finds them).
- preload/load("res://...") and .tscn ext_resources are load refs:
  privrepomap refs res://scripts/player.gd finds every scene/script using that file.
- Autoload names from project.godot resolve to their script.

## Swift specifics

- class / struct / enum / actor / protocol / extension / typealias / case / init are
  reported with their real kind; methods carry their container (Type.method).
- impls P lists conformers, subclasses and extensions of P.

## When to use rg instead

Free-text search, string literals, comments, docs, config/JSON, and languages the
index does not cover (see privrepomap stats). If privrepomap reports "(no results)"
for something you expect to exist, fall back to rg.

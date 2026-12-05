# GDScript / Godot 4: what privrepomap supports

Grammar: `tree-sitter-gdscript` (via tree-sitter-language-pack, `privrepomap-fetch-grammars gdscript`). Query: `src/privrepomap/queries/tree-sitter-language-pack/gdscript-tags.scm`. Godot project links (autoloads, `res://` paths, scenes) come from `src/privrepomap/godot.py` for every file under a `project.godot`, including projects nested inside a larger repo.

Every row marked ✅ is verified by `tests/test_supports.py` against the fixture in
`tests/fixtures/languages/gdscript/`. The test parses this table and checks that the extractor emits the
**Index kind** listed (`sym:<kind>` = a definition, `ref:<kind>` = a reference).
Use those kinds with `privrepomap find --kind` / `privrepomap refs --kind`.

Status: ✅ supported · ⚠️ partial (see notes) · ❌ not supported

## Definitions

| Feature | Status | Index kind | Notes |
|---|---|---|---|
| `class_name` scripts | ✅ | `sym:class` | the script's members get it as container |
| Inner classes (`class Foo:`) | ✅ | `sym:class` | |
| Functions / methods (incl. `static func`) | ✅ | `sym:method` | `function` when the script has no `class_name` |
| Constructors (`_init`) | ✅ | `sym:constructor` | |
| Signals | ✅ | `sym:signal` | |
| Constants (incl. preload aliases) | ✅ | `sym:constant` | enum members are also `constant` |
| Enums | ✅ | `sym:enum` | |
| Member variables (`var`, `@export`, `@onready`) | ✅ | `sym:property` | function locals excluded |
| Autoload singletons (`project.godot`) | ✅ | `sym:autoload` | `Events.foo()` resolves to the autoloaded script |
| Files as `res://` resources | ✅ | `sym:resource` | hidden from `find` unless you search a `res://` path |

## References / edges

| Feature | Status | Index kind | Notes |
|---|---|---|---|
| Calls (`f()`, `obj.f()`, `Class.f()`) | ✅ | `ref:call` | with the enclosing function as scope |
| Attribute access (`Game.stats.kills`) | ✅ | `ref:member` | |
| Type hints, `is` / `as`, `Array[T]` | ✅ | `ref:type` | |
| `extends Foo` / `class X extends Foo` | ✅ | `ref:inherits` | → `impls Foo` (transitive) |
| Identifiers passed as arguments | ✅ | `ref:arg` | values and callbacks (`tween_callback(_done)`); `callers` includes them only for functions |
| Signal emit: `sig.emit()`, `emit_signal("sig")` | ✅ | `ref:emit` | → `callers sig` |
| Signal connect: `sig.connect(cb)`, scene `[connection]` | ✅ | `ref:connect` | both the signal and the handler method |
| `preload` / `load` / `extends "res://..."` / scene `ext_resource` | ✅ | `ref:load` | `refs res://path.gd` lists every user of a file |
| Scene (`.tscn`) node tree, groups, `get_node("path")` | ❌ | | node paths are strings; use rg |
| Callables by string (`Callable(self, "m")`, `call("m")`) | ❌ | | |
| C# Godot scripts | ⚠️ | | indexed as C# when the `csharp` grammar is installed; no Godot links |

## Known gaps

- Name-based resolution (no type inference): `player.take_damage()` links to every
  `take_damage` definition; qualify with `Player.take_damage`.
- `.import` / `.uid` sidecars, `.godot/` and binary assets are never read.

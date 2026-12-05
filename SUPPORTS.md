# Language support

privrepomap indexes definitions and references with tree-sitter tags queries
(`queries/`) plus Godot project awareness (`src/privrepomap/godot.py`).

## Fully supported (verified by `tests/test_supports.py`)

| Language | Details | Definitions | Calls / callers / callees | Inheritance → `impls` | Extras |
|---|---|---|---|---|---|
| Swift | [docs/languages/swift/SUPPORTS.md](docs/languages/swift/SUPPORTS.md) | class, struct, enum, case, actor, protocol, extension, typealias, func, init, property | ✅ | classes, conformance, extensions | imports |
| GDScript / Godot 4 | [docs/languages/gdscript/SUPPORTS.md](docs/languages/gdscript/SUPPORTS.md) | class_name, inner class, func, _init, signal, const, enum, var/@export, autoload | ✅ (+ signal emit/connect) | `extends` (transitive) | res:// preload/load, .tscn scripts & [connection]s, nested projects |
| Python | [docs/languages/python/SUPPORTS.md](docs/languages/python/SUPPORTS.md) | class, def, method, module constant | ✅ | `class A(B)` | type hints, from-imports |
| JavaScript | [docs/languages/javascript/SUPPORTS.md](docs/languages/javascript/SUPPORTS.md) | class, method, function, arrow-const | ✅ | `extends` | new, imports |

## Bundled queries, not verified

These ship upstream tags queries. Definitions and references usually work, but no
fixture test covers them, and kinds may be coarser (often only `function`/`class`
and `call`): arduino, c, c_sharp/csharp, chatito, commonlisp, cpp, d, dart, elisp,
elixir, elm, gleam, go, hcl, java, kotlin, lua, ocaml, ocaml_interface, php, pony,
properties, ql, r, racket, ruby, rust, scala, solidity, typescript, udev.

Each needs its grammar installed once (the only networked step):
`privrepomap-fetch-grammars <lang>`. Files whose grammar is missing are listed by
`privrepomap stats` (`missing_grammar_files`) and retried after installation.

## Not supported

Shell scripts (no tags query), Objective-C, Metal/GLSL shaders, `.gdshader`,
Xcode project files, storyboards.

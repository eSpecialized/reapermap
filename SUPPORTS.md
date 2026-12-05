# Language support

privrepomap indexes definitions and references with tree-sitter tags queries
(`src/privrepomap/queries/`) plus Godot project awareness (`src/privrepomap/godot.py`).

## Fully supported (verified by `tests/test_supports.py`)

| Language | Details | Definitions | Calls / callers / callees | Inheritance → `impls` | Extras |
|---|---|---|---|---|---|
| Swift | [docs/languages/swift/SUPPORTS.md](docs/languages/swift/SUPPORTS.md) | class, struct, enum, case, actor, protocol, extension, typealias, func, init, property | ✅ | classes, conformance, extensions | imports |
| GDScript / Godot 4 | [docs/languages/gdscript/SUPPORTS.md](docs/languages/gdscript/SUPPORTS.md) | class_name, inner class, func, _init, signal, const, enum, var/@export, autoload | ✅ (+ signal emit/connect) | `extends` (transitive) | res:// preload/load, .tscn scripts & [connection]s, nested projects |
| Python | [docs/languages/python/SUPPORTS.md](docs/languages/python/SUPPORTS.md) | class, def, method, module constant | ✅ | `class A(B)` | type hints, from-imports |
| JavaScript | [docs/languages/javascript/SUPPORTS.md](docs/languages/javascript/SUPPORTS.md) | class, method, function, arrow-const | ✅ | `extends` | new, imports |
| C | [docs/languages/c/SUPPORTS.md](docs/languages/c/SUPPORTS.md) | function, prototype, struct/union, field, enum, enum value, typedef, macro, global | ✅ | — | `#include` → `impact header.h`, reads of globals/macros |
| C++ | [docs/languages/cpp/SUPPORTS.md](docs/languages/cpp/SUPPORTS.md) | class, struct, namespace, function, method (incl. `A::m`), ctor/dtor, prototype, field, enum, `using`/typedef, macro | ✅ (+ `new T`) | base classes | `#include`, `.h` sniffed as C or C++ |

## Bundled queries, not verified

These ship upstream tags queries. Definitions and references usually work, but no
fixture test covers them, and kinds may be coarser (often only `function`/`class`
and `call`): arduino, c_sharp/csharp, chatito, commonlisp, d, dart, elisp,
elixir, elm, gleam, go, hcl, java, kotlin, lua, ocaml, ocaml_interface, php, pony,
properties, ql, r, racket, ruby, rust, scala, solidity, typescript, udev.

References resolve only within a language family (C/C++/Objective-C share one; JS/TS share
one; Java/Kotlin/Scala share one; C# is one; GDScript and Godot scenes share one); Swift may also reach a C/C++ name it does not define
itself (bridging headers). A GDScript `fx` is never a use of a C `fx`.

Each needs its grammar installed once (the only networked step):
`privrepomap setup <lang>` (or `privrepomap-fetch-grammars <lang>`). Files whose grammar is missing are listed by
`privrepomap stats` (`missing_grammar_files`) and retried after installation.

## Not supported

Shell scripts (no tags query), Objective-C (`.m`/`.mm`, and `.h` headers with `@interface`, which
are recorded but not parsed), Metal/GLSL shaders, `.gdshader`,
Xcode project files, storyboards.

# Swift: what privrepomap supports

Grammar: `tree-sitter-swift` (via tree-sitter-language-pack, installed with `privrepomap-fetch-grammars swift`). Query: `src/privrepomap/queries/tree-sitter-language-pack/swift-tags.scm`.

Every row marked ✅ is verified by `tests/test_supports.py` against the fixture in
`tests/fixtures/languages/swift/`. The test parses this table and checks that the extractor emits the
**Index kind** listed (`sym:<kind>` = a definition, `ref:<kind>` = a reference).
Use those kinds with `privrepomap find --kind` / `privrepomap refs --kind`.

Status: ✅ supported · ⚠️ partial (see notes) · ❌ not supported

## Definitions

| Feature | Status | Index kind | Notes |
|---|---|---|---|
| Classes | ✅ | `sym:class` | incl. `final`, nested |
| Structs | ✅ | `sym:struct` | |
| Enums | ✅ | `sym:enum` | |
| Enum cases | ✅ | `sym:case` | each name in `case a, b` |
| Actors | ✅ | `sym:actor` | |
| Protocols (interfaces) | ✅ | `sym:protocol` | protocol requirements are `method` with the protocol as container |
| Extensions | ✅ | `sym:extension` | named after the extended type; members get that type as container |
| Type aliases | ✅ | `sym:typealias` | |
| Top-level functions | ✅ | `sym:function` | |
| Methods (incl. static, override) | ✅ | `sym:method` | `Type.method` qualifies queries |
| Initializers / deinit | ✅ | `sym:constructor` | reported as `init` / `deinit` |
| Properties (stored/computed, static) | ✅ | `sym:property` | function-local `let`/`var` are excluded |
| Subscripts | ⚠️ | `sym:method` | named after the first parameter |
| Macros (`macro`, `#expr`, `@attached`) | ❌ | | not captured |

## References / edges

| Feature | Status | Index kind | Notes |
|---|---|---|---|
| Calls (`f()`, `Type()`, `x.f()`) | ✅ | `ref:call` | with the enclosing function as scope → `callers`, `callees` |
| Member access (`x.prop`) | ✅ | `ref:member` | |
| Type usage (annotations, generics, returns) | ✅ | `ref:type` | |
| Inheritance & protocol conformance | ✅ | `ref:inherits` | classes, structs, enums, extensions → `impls` |
| Imports | ✅ | `ref:import` | module names |
| Dynamic dispatch / protocol witness resolution | ❌ | | `callees` resolves by name; overloads are listed as ambiguous |
| Objective-C / Interface Builder links | ❌ | | |

## Known gaps

- Name-based resolution: two types with a method of the same name are both offered
  (`callees` marks them `+ambiguous`). Qualify with `Type.method`.
- `.xcodeproj`, `.storyboard` and `Package.swift` dependency graphs are not parsed.

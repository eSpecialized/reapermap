# JavaScript: what privrepomap supports

Grammar: `tree-sitter-javascript`. Query: `src/privrepomap/queries/tree-sitter-language-pack/javascript-tags.scm`. TypeScript uses the separate `typescript` query and is not verified here.

Every row marked ✅ is verified by `tests/test_supports.py` against the fixture in
`tests/fixtures/languages/javascript/`. The test parses this table and checks that the extractor emits the
**Index kind** listed (`sym:<kind>` = a definition, `ref:<kind>` = a reference).
Use those kinds with `privrepomap find --kind` / `privrepomap refs --kind`.

Status: ✅ supported · ⚠️ partial (see notes) · ❌ not supported

## Definitions

| Feature | Status | Index kind | Notes |
|---|---|---|---|
| Classes | ✅ | `sym:class` | |
| Methods | ✅ | `sym:method` | `constructor` is skipped by the upstream query |
| Function declarations | ✅ | `sym:function` | |
| Arrow / function-expression constants | ✅ | `sym:function` | `const f = () => ...` |

## References / edges

| Feature | Status | Index kind | Notes |
|---|---|---|---|
| Calls (`f()`, `obj.f()`) | ✅ | `ref:call` | with enclosing function as scope |
| `new Foo()` | ✅ | `ref:type` | |
| `class A extends B` | ✅ | `ref:inherits` | |
| `import { a } from` | ✅ | `ref:import` | |
| CommonJS `require` | ❌ | | |

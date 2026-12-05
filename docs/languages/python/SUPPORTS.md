# Python: what privrepomap supports

Grammar: `tree-sitter-python`. Query: `src/privrepomap/queries/tree-sitter-language-pack/python-tags.scm`.

Every row marked ✅ is verified by `tests/test_supports.py` against the fixture in
`tests/fixtures/languages/python/`. The test parses this table and checks that the extractor emits the
**Index kind** listed (`sym:<kind>` = a definition, `ref:<kind>` = a reference).
Use those kinds with `privrepomap find --kind` / `privrepomap refs --kind`.

Status: ✅ supported · ⚠️ partial (see notes) · ❌ not supported

## Definitions

| Feature | Status | Index kind | Notes |
|---|---|---|---|
| Classes | ✅ | `sym:class` | |
| Functions | ✅ | `sym:function` | |
| Methods | ✅ | `sym:method` | container = class |
| Module-level constants | ✅ | `sym:constant` | simple `NAME = ...` assignments |
| Instance attributes (`self.x = ...`) | ❌ | | |

## References / edges

| Feature | Status | Index kind | Notes |
|---|---|---|---|
| Calls | ✅ | `ref:call` | with enclosing function as scope |
| Inheritance (`class A(B)`) | ✅ | `ref:inherits` | |
| Type annotations | ✅ | `ref:type` | |
| `from x import a` | ✅ | `ref:import` | |
| Attribute reads (`obj.attr` without call) | ❌ | | |

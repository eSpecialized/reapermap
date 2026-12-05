# C: what privrepomap supports

Grammar: `tree-sitter-c`. Query: `queries/tree-sitter-language-pack/c-tags.scm`, refined in
`src/privrepomap/extract.py` (`_c_refine`). Files: `.c`, and `.h` headers that do not use C++
syntax (see [the C++ page](../cpp/SUPPORTS.md) for how a header is classified).

Every row marked ✅ is verified by `tests/test_supports.py` against the fixture in
`tests/fixtures/languages/c/`. The test parses this table and checks that the extractor emits the
**Index kind** listed (`sym:<kind>` = a definition, `ref:<kind>` = a reference).
Use those kinds with `privrepomap find --kind` / `privrepomap refs --kind`.

Status: ✅ supported · ⚠️ partial (see notes) · ❌ not supported

## Definitions

| Feature | Status | Index kind | Notes |
|---|---|---|---|
| Functions (with a body) | ✅ | `sym:function` | span covers the body, so `callees` works |
| Prototypes (declarations without a body) | ✅ | `sym:prototype` | listed after the definition in `find` / `context` |
| Structs and unions | ✅ | `sym:struct` | unions are reported as `struct` |
| Struct / union fields | ✅ | `sym:property` | container = struct |
| Enums | ✅ | `sym:enum` | |
| Enum values | ✅ | `sym:case` | container = enum |
| Typedefs | ✅ | `sym:typealias` | `typedef struct P {...} P;` gives both `struct P` and `typealias P` |
| Macros (`#define`, function-like too) | ✅ | `sym:macro` | include guards are skipped |
| File-scope variables | ✅ | `sym:variable` | locals and parameters are not indexed; `extern` declarations are |
| The file itself (for `#include`) | ✅ | `sym:file` | graph-only `include:<basename>`; hidden from `find`/`outline` unless searched as `include:x.h` |
| Function-pointer variables (`void (*cb)(int)`) | ❌ | | |

## References / edges

| Feature | Status | Index kind | Notes |
|---|---|---|---|
| Calls (`f()`, `obj.f()`, `p->f()`, macro calls) | ✅ | `ref:call` | with the enclosing function as scope |
| Type uses | ✅ | `ref:type` | |
| Field access (`s.x`, `p->x`) | ✅ | `ref:member` | |
| Functions / constants passed as values (`f(cb)`, `x = cb`) | ✅ | `ref:arg` | counted as call sites by `callers` for functions |
| Reads of globals, enum values and macros | ✅ | `ref:read` | names are not scope-resolved: a local `v` is a read of any `v` |
| `#include "x.h"` / `#include <x.h>` | ✅ | `ref:import` | links to the file named `x.h` (by basename), so `impact x.h` lists includers |

## Resolution

References resolve by name within the C family (C, C++, Objective-C). A Swift file can also
reach a C definition (bridging header / module map) when Swift has no definition of that name.
A GDScript, Python or JavaScript identifier never resolves to a C definition.

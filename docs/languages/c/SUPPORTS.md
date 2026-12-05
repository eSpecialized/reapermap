# C: what privrepomap supports

Grammar: `tree-sitter-c`. Query: `src/privrepomap/queries/tree-sitter-language-pack/c-tags.scm`, refined in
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
| Struct / union fields | ✅ | `sym:property` | container = struct, or the typedef name for `typedef struct { ... } X;`; function-pointer fields too |
| Enums | ✅ | `sym:enum` | |
| Enum values | ✅ | `sym:case` | container = enum, or the typedef name for `typedef enum { ... } X;` |
| Typedefs | ✅ | `sym:typealias` | incl. function-pointer typedefs; `typedef struct P {...} P;` gives both `struct P` and `typealias P` |
| Macros (`#define`, function-like too) | ✅ | `sym:macro` | include guards are skipped |
| File-scope variables | ✅ | `sym:variable` | incl. function pointers and `char *names[]`; locals, parameters and K&R parameter declarations are not indexed; `extern` declarations are |
| The file itself (for `#include`) | ✅ | `sym:file` | graph-only `include:x.h`, `include:dir/x.h`, `include:a/dir/x.h`; hidden from `find`/`outline` unless searched as `include:...` |
| Definitions in both branches of `#if`/`#else` | ⚠️ | | both are indexed, so `callees` may report `+ambiguous` |

## References / edges

| Feature | Status | Index kind | Notes |
|---|---|---|---|
| Calls (`f()`, `obj.f()`, `p->f()`, macro calls) | ✅ | `ref:call` | with the enclosing function as scope |
| Type uses | ✅ | `ref:type` | |
| Field access (`s.x`, `p->x`) | ✅ | `ref:member` | |
| Functions / constants passed as values (`f(cb)`, `x = cb`) | ✅ | `ref:arg` | counted as call sites by `callers` for functions |
| Reads of globals, enum values and macros | ✅ | `ref:read` | names are not scope-resolved: a local `v` is a read of any `v` |
| `#include "x.h"` / `#include <x.h>` | ✅ | `ref:import` | `#include "dir/x.h"` links to a `dir/x.h`; a bare `x.h` links to every `x.h` (include paths are not read); includes inside `#if 0` still count |

## Resolution

References resolve by name within the C family (C, C++, Objective-C). A Swift file can also
reach a C definition (bridging header / module map) when Swift has no definition of that name,
for calls, type uses, base types and function arguments only, and only to functions, prototypes,
types, macros, enum values and variables: a Swift `items.count` is never a use of a C field
`count`. The bridge is applied by the index (`callers`, `refs`, `impact`, ranks); the token-budgeted
map links only within a family. A GDScript, Python or JavaScript identifier never resolves to a C
definition.

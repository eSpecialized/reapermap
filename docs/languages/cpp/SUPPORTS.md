# C++: what privrepomap supports

Grammar: `tree-sitter-cpp`. Query: `src/privrepomap/queries/tree-sitter-language-pack/cpp-tags.scm`, refined in
`src/privrepomap/extract.py` (`_c_refine`).

Files: `.cpp .cc .cxx .c++ .hpp .hh .hxx .h++ .inl .ipp .tpp`, and `.h` headers that use C++
syntax outside comments and strings: `namespace`, `template <`, `class X {` / `class X :`,
`public:`/`private:`/`protected:`, `using X =`, `enum class`, `A::b`, `virtual`, `constexpr`,
`nullptr`, `noexcept`, `decltype` or `operator==`-style overloads (`src/privrepomap/langs.py`, `is_cpp_header`). A `.h` with Objective-C `@interface`/`@protocol`/`@implementation` is recorded as `objc` and
not parsed (no Objective-C query yet). Any other `.h` is parsed as C.

Every row marked ✅ is verified by `tests/test_supports.py` against the fixture in
`tests/fixtures/languages/cpp/`. The test parses this table and checks that the extractor emits the
**Index kind** listed (`sym:<kind>` = a definition, `ref:<kind>` = a reference).
Use those kinds with `privrepomap find --kind` / `privrepomap refs --kind`.

Status: ✅ supported · ⚠️ partial (see notes) · ❌ not supported

## Definitions

| Feature | Status | Index kind | Notes |
|---|---|---|---|
| Classes | ✅ | `sym:class` | container = enclosing namespace |
| Structs and unions | ✅ | `sym:struct` | |
| Namespaces | ✅ | `sym:namespace` | nested namespaces nest; `namespace A::B {}` is `B` inside `A` |
| Free functions and function templates | ✅ | `sym:function` | |
| Methods (in-class bodies and out-of-line `A::m`) | ✅ | `sym:method` | container = class, also for `A::m` in a `.cpp` (`A::B::m` gets `B`); an out-of-line `ns::f` whose namespace is declared only in another file is reported as a method of `ns` |
| Constructors (`A()`, `A::A()`) | ✅ | `sym:constructor` | |
| Destructors (`~A()`, `A::~A()`) | ✅ | `sym:destructor` | named `~A` |
| Prototypes and in-class method declarations | ✅ | `sym:prototype` | listed after definitions in `find` / `context` |
| Data members | ✅ | `sym:property` | |
| Enums (incl. `enum class`) and their values | ✅ | `sym:enum` | values are `sym:case` |
| Enum values | ✅ | `sym:case` | |
| `typedef` and `using X = ...` | ✅ | `sym:typealias` | |
| Macros | ✅ | `sym:macro` | include guards skipped |
| File- and namespace-scope variables | ✅ | `sym:variable` | |
| The file itself (for `#include`) | ✅ | `sym:file` | graph-only `include:<basename>` |
| Operator overloads (`operator==`) | ❌ | | |
| Concepts, `friend` declarations | ❌ | | |

## References / edges

| Feature | Status | Index kind | Notes |
|---|---|---|---|
| Calls (`f()`, `obj.m()`, `p->m()`, `ns::f()`, `A::B::f()`, `f<T>()`) | ✅ | `ref:call` | receiver types are not resolved: `p->area()` is a call of every `area` |
| `new T(...)` | ✅ | `ref:call` | counted as a call of `T` |
| Base classes (`class B : public A`, `ns::A`, `A<T>`) | ✅ | `ref:inherits` | drives `impls` |
| Type uses (incl. `ns::` qualifiers) | ✅ | `ref:type` | |
| Member access | ✅ | `ref:member` | |
| Functions / constants passed as values | ✅ | `ref:arg` | |
| Reads of globals, enum values and macros | ✅ | `ref:read` | |
| `#include` | ✅ | `ref:import` | by basename; `impact shape.hpp` lists includers |
| Constructor calls without `new` (`Rect r(1, 2);`, `Base(...)` in an init list) | ❌ | | |
| Overload / template resolution | ❌ | | name-based like every language here |

## Resolution

Same as [C](../c/SUPPORTS.md#resolution): C, C++ and Objective-C share one family; Swift may
reach C/C++ names it does not define itself.

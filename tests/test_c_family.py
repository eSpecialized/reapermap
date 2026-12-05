"""C/C++ specifics: header sniffing, #include links, language-family resolution."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from privrepomap import query
from privrepomap.index import Index
from privrepomap.langs import detect_lang, family, include_tags, is_cpp_header, resolves

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "languages"


@pytest.mark.parametrize("code,cpp", [
    ("int f(void);\n#ifdef __cplusplus\nextern \"C\" {\n#endif\n", False),
    ("typedef struct P { int x; } P;\n", False),
    ("/* class Foo { */\nint g(void);\n", False),
    ('const char *s = "a::b";\n', False),
    ("struct S;\nclass Foo;\n", False),
    ("namespace geo {\n}\n", True),
    ("class Foo : public Bar {\n};\n", True),
    ("class Foo\n{\npublic:\n};\n", True),
    ("template <typename T> T id(T v);\n", True),
    ("std::string name();\n", True),
])
def test_is_cpp_header(code, cpp):
    assert is_cpp_header(code) is cpp


def test_detect_lang_suffixes_and_headers(tmp_path):
    assert detect_lang("x.hh") == "cpp"
    assert detect_lang("x.inl") == "cpp"
    assert detect_lang("x.cpp") == "cpp"
    assert detect_lang("x.c") == "c"
    h = tmp_path / "legacy.h"
    h.write_text("class Legacy {\npublic:\n  Legacy();\n};\n")
    assert detect_lang(str(h)) == "cpp"
    assert detect_lang(str(h), "int f(void);\n") == "c"


def test_include_tags():
    tags = include_tags("src/a.c", '#include "lib/shapes.h"\n  #  include <stdio.h>\nint x;\n')
    assert (1, "include:a.c", "def") in tags
    assert (1, "include:src/a.c", "def") in tags
    assert (1, "include:lib/shapes.h", "ref") in tags
    assert (2, "include:stdio.h", "ref") in tags


def test_family_resolution():
    assert family("cpp") == family("c") == family("objc") == "c"
    assert family(None) == family("gdscript") == "godot"
    assert resolves("c", "c", True)
    assert not resolves("gdscript", "c", False)
    assert not resolves("python", "c", False)
    assert resolves("swift", "c", False)        # bridging header
    assert not resolves("swift", "c", True)     # Swift's own definition wins


@pytest.fixture()
def mixed(tmp_path):
    root = tmp_path / "repo"
    shutil.copytree(FIXTURES / "c", root / "native")
    shutil.copytree(FIXTURES / "cpp", root / "cxx")
    (root / "game").mkdir()
    # A GDScript `fx` and `shape_area` are not the C ones.
    (root / "game" / "fx.gd").write_text(
        "extends Node\nvar fx = 1\nfunc go():\n\tshape_area(fx)\n")
    (root / "app").mkdir()
    (root / "app" / "Bridge.swift").write_text(
        "func run() {\n    shape_scale(nil, 2)\n}\n")
    ix = Index(str(root))
    ix.refresh(full=True)
    yield ix
    ix.close()


class _Args:
    json = False
    limit = 1000


def _run(capsys, fn, ix, **kw):
    args = _Args()
    for k, v in kw.items():
        setattr(args, k, v)
    fn(ix, args)
    return capsys.readouterr().out


def test_callers_stay_in_language_family(mixed, capsys):
    out = _run(capsys, query.cmd_callers, mixed, name="shape_area")
    assert "native/main.c" in out
    assert "fx.gd" not in out  # GDScript has no shape_area definition and no C bridge


def test_swift_reaches_c_through_bridge(mixed, capsys):
    out = _run(capsys, query.cmd_callers, mixed, name="shape_scale")
    assert "app/Bridge.swift" in out
    assert "native/shapes.c" in out


def test_impact_of_header_lists_includers_not_other_languages(mixed, capsys):
    out = _run(capsys, query.cmd_impact, mixed, target="native/shapes.h", max_defs=5)
    assert "native/main.c" in out
    assert "native/shapes.c" in out
    assert "fx.gd" not in out


def test_cpp_out_of_line_methods_and_callees(mixed, capsys):
    rows = mixed.symbols("s.name = 'area' AND s.kind = 'method'")
    assert {r["container"] for r in rows} == {"Circle", "Rect"}
    out = _run(capsys, query.cmd_callees, mixed, name="Circle.area")
    assert "clampValue" in out and "shape.hpp" in out
    out = _run(capsys, query.cmd_impls, mixed, name="Shape", depth=2)
    assert "Circle" in out and "Rect" in out and "Legacy" in out


def test_include_link_hidden_from_find(mixed, capsys):
    out = _run(capsys, query.cmd_find, mixed, name="shapes", exact=False, kind=None)
    assert "include:" not in out
    out = _run(capsys, query.cmd_find, mixed, name="include:shapes.h", exact=True, kind=None)
    assert "native/shapes.h" in out


def test_legacy_h_parsed_as_cpp(mixed):
    (lang,) = mixed.conn.execute(
        "SELECT lang FROM files WHERE path = 'cxx/legacy.h'").fetchone()
    assert lang == "cpp"


# ---- review round 1 regressions ---------------------------------------------

@pytest.mark.parametrize("code", [
    "enum class E { A };\n",
    "using Foo = int;\n",
    "struct S { virtual void f(); };\n",
    "struct S { static constexpr int K = 3; };\n",
    "bool operator==(const S&, const S&);\n",
])
def test_is_cpp_header_more_markers(code):
    assert is_cpp_header(code)


def _write(root: Path, files: dict) -> Index:
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    ix = Index(str(root))
    ix.refresh(full=True)
    return ix


def test_block_scope_declarations_are_not_prototypes(tmp_path):
    ix = _write(tmp_path, {"b.cpp": "class Rect { public: Rect(int, int); };\n"
                                    "void run(int w, int h) { Rect r(w, h); int helper2(int); }\n"})
    names = {n for (n,) in ix.conn.execute("SELECT name FROM symbols WHERE kind='prototype'")}
    ix.close()
    assert names == {"Rect"}


def test_map_path_drops_locals_and_include_guards(tmp_path):
    from privrepomap.repomap import RepoMap

    (tmp_path / "a.h").write_text("#ifndef A_H\n#define A_H\nint compute(int x);\n#endif\n")
    (tmp_path / "a.c").write_text('#include "a.h"\n'
                                  "int compute(int x) { int localvar = x + 1; return localvar; }\n")
    rm = RepoMap(root=str(tmp_path))
    defs = {t.name for f in ("a.h", "a.c") for t in rm.get_tags_raw(str(tmp_path / f), f)
            if t.kind == "def"}
    assert "compute" in defs and "include:a.h" in defs
    assert "localvar" not in defs and "A_H" not in defs


def test_prototype_next_to_definition_is_not_ambiguous(tmp_path, capsys):
    ix = _write(tmp_path, {"m.c": "int add(int a, int b);\nint add(int a, int b) { return a + b; }\n"
                                  "int go(void) { return add(1, 2); }\n"})
    out = _run(capsys, query.cmd_callees, ix, name="go")
    ix.close()
    assert "add  -> m.c:2" in out and "ambiguous" not in out


# ---- review round 2 regressions ---------------------------------------------

def test_swift_member_does_not_bridge_to_c_field(tmp_path, capsys):
    ix = _write(tmp_path, {
        "buf.h": "typedef struct { int count; } Buf;\nint compute(int);\n",
        "App.swift": "func f(items: [Int]) -> Int { return items.count + compute(1) }\n"})
    refs = _run(capsys, query.cmd_refs, ix, name="count", kind=None)
    impact = _run(capsys, query.cmd_impact, ix, target="buf.h", max_defs=3)
    callers = _run(capsys, query.cmd_callers, ix, name="compute")
    ix.close()
    assert "App.swift" not in refs
    assert "via compute" in impact and "count" not in impact
    assert "App.swift" in callers


def test_include_with_directory_picks_the_right_header(tmp_path, capsys):
    ix = _write(tmp_path, {
        "sub1/util.h": "int util_a(void);\n",
        "sub2/util.h": "int util_b(void);\n",
        "b.c": '#include "sub2/util.h"\nint b(void) { return 0; }\n',
        "c.c": '#include "util.h"\nint c(void) { return 0; }\n'})
    one = _run(capsys, query.cmd_impact, ix, target="sub1/util.h", max_defs=3)
    two = _run(capsys, query.cmd_impact, ix, target="sub2/util.h", max_defs=3)
    ix.close()
    assert "b.c" not in one and "c.c" in one   # bare "util.h" can mean either
    assert "b.c" in two and "c.c" in two


def test_impact_counts_defs_within_family(tmp_path, capsys):
    ix = _write(tmp_path, {
        "util.h": "int compute(int);\n",
        "util.c": "int compute(int x) { return x; }\n",
        "main.c": "int main(void) { return compute(1); }\n",
        "p.py": "def compute():\n    pass\n",
        "z.js": "function compute() {}\n",
        "w.js": "function compute() {}\n"})
    out = _run(capsys, query.cmd_impact, ix, target="util.h", max_defs=3)
    ix.close()
    assert "main.c" in out


def test_c_declarator_shapes(tmp_path):
    ix = _write(tmp_path, {
        "t.c": "typedef struct { int a; int (*open)(void); } Pair;\n"
               "typedef enum { RED } Color;\ntypedef void (*cb_t)(int);\nint (*fp)(int);\n"
               "const char *names[] = {0};\nint old(a, b) int a; char *b; { return a; }\n"
               "static void use(int (*h)(int)) { int (*local)(int) = h; }\n",
        "ns.cpp": "namespace A { }\nnamespace A::B { void deep() {} }\n"})
    rows = {(n, k, c) for n, k, c in ix.conn.execute(
        "SELECT name, kind, container FROM symbols WHERE kind <> 'file'")}
    ix.close()
    assert {("a", "property", "Pair"), ("open", "property", "Pair"), ("RED", "case", "Color"),
            ("cb_t", "typealias", ""), ("fp", "variable", ""), ("names", "variable", ""),
            ("A", "namespace", ""), ("B", "namespace", "A"),
            ("deep", "function", "A.B")} <= rows
    assert not {n for n, _k, _c in rows} & {"b", "h", "local"}


def test_objc_header_sniff_and_c_keywords_not_cpp():
    assert detect_lang("x.h", "@interface Foo : NSObject\n@end\n") == "objc"
    assert not is_cpp_header('static_assert(sizeof(int) == 4, "x");\nextern int override;\n')


# ---- review round 3 regressions ---------------------------------------------

@pytest.mark.parametrize("include,ref", [
    ('#include "./a/../b/x.h"', "include:b/x.h"),
    ('#include "..\\\\sub\\\\x.h"', "include:sub/x.h"),
    ("#import <Foo/Foo.h>", "include:Foo/Foo.h"),
    ('#include "/abs/p/q/r/x.h"', "include:q/r/x.h"),
])
def test_include_path_normalization(include, ref):
    assert (1, ref, "ref") in include_tags("m.c", include + "\n")


def test_include_in_block_comment_ignored():
    tags = include_tags("m.c", '/*\n#include "old.h"\n*/\n#include "new.h"\n')
    assert (4, "include:new.h", "ref") in tags
    assert not any(n == "include:old.h" for _l, n, _k in tags)


def test_nested_namespace_is_found_by_qualified_name(tmp_path, capsys):
    ix = _write(tmp_path, {"n.cpp": "namespace A::B { void deep() {} }\n"})
    out = _run(capsys, query.cmd_find, ix, name="A.B", exact=True, kind=None)
    ix.close()
    assert "namespace" in out and "n.cpp:1" in out


def _map_ranks(root: Path, files: dict) -> dict:
    from privrepomap.repomap import RepoMap

    for rel, text in files.items():
        (root / rel).write_text(text)
    rm = RepoMap(root=str(root))
    ranked, _report = rm.get_ranked_tags([], [str(root / f) for f in files])
    best: dict = {}
    for score, tag in ranked:
        best[tag.rel_fname] = max(score, best.get(tag.rel_fname, 0.0))
    return best


def test_map_graph_bridges_swift_to_c_but_not_gdscript(tmp_path):
    files = {"c.h": "int pt_len(int);\n", "c.c": "int pt_len(int x) { return x; }\n",
             "t.py": "def other():\n    pass\n"}
    (tmp_path / "s").mkdir()
    (tmp_path / "g").mkdir()
    swift = _map_ranks(tmp_path / "s", dict(files, **{"s.swift": "func f() { _ = pt_len(1) }\n"}))
    gd = _map_ranks(tmp_path / "g", dict(files, **{"g.gd": "extends Node\nfunc f():\n\tpt_len(1)\n"}))
    # Swift's call lifts the C definition above an unrelated file; GDScript's does not.
    assert swift["c.c"] > swift["t.py"]
    assert gd["c.c"] <= gd["t.py"] + 1e-9


def test_callees_across_bridge_skip_c_fields(tmp_path, capsys):
    ix = _write(tmp_path, {
        "buf.h": "typedef struct { int count; } Buf;\nint compute(int);\n",
        "App.swift": "func go() -> Int {\n    return compute(1) + count()\n}\n"})
    out = _run(capsys, query.cmd_callees, ix, name="go")
    ix.close()
    assert "compute  -> buf.h:2" in out
    assert "count  ->" not in out

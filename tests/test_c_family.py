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
    assert (1, "include:shapes.h", "ref") in tags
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

"""Regression tests for code-review findings (Codex review, round 2).

Each test reproduces one reported bug; it failed before the fix.
"""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

from privrepomap import extract, filescan, query
from privrepomap.index import Index

REPO = Path(__file__).resolve().parents[1]
FIXTURES = REPO / "tests" / "fixtures" / "languages"


def _mk(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(text, bytes):
            p.write_bytes(text)
        else:
            p.write_text(text, encoding="utf-8")
    (root / ".git").mkdir(exist_ok=True)
    return root


def _q(capsys, *argv):
    rc = query.main(list(argv))
    cap = capsys.readouterr()
    return rc, cap.out


def _bump(path: Path) -> None:
    st = path.stat()
    os.utime(path, (st.st_atime, st.st_mtime + 5))


PEM_BODY = "MIIEowIBAAKCAQEAzQ1234567890abcdefghijklmnop"


# 1 [P1] truncated context must not expose a cut PEM block
def test_truncated_context_redacts_pem(tmp_path, capsys):
    root = _mk(tmp_path, {"k.py": (
        "def key():\n"
        '    return """-----BEGIN RSA PRIVATE KEY-----\n'
        f"{PEM_BODY}\n{PEM_BODY}\n{PEM_BODY}\n"
        '-----END RSA PRIVATE KEY-----"""\n')})
    _, out = _q(capsys, "context", "key", "--lines", "3", "--root", str(root))
    _, out2 = _q(capsys, "context", "key", "--lines", "3", "--json", "--root", str(root))
    assert PEM_BODY not in out + out2


# 2 [P2] a new .gitignore next to an edited file still triggers a rescan
def test_new_gitignore_next_to_edit_is_seen(tmp_path):
    root = _mk(tmp_path, {"pkg/a.py": "def a():\n    pass\n", "pkg/b.py": "def b_gone():\n    pass\n"})
    ix = Index(str(root))
    ix.refresh()
    time.sleep(0.02)
    (root / "pkg" / ".gitignore").write_text("b.py\n")
    (root / "pkg" / "a.py").write_text("def a():\n    return 1\n")
    ix.update_paths([str(root / "pkg" / "a.py")])
    ix.refresh()
    assert not ix.symbols("s.name = ?", ["b_gone"])


def test_new_project_godot_next_to_edit_is_seen(tmp_path):
    root = _mk(tmp_path, {"game/a.gd": "extends Node\nfunc a():\n\tpass\n",
                          "game/b.gd": "extends Node\nfunc b():\n\tpass\n"})
    ix = Index(str(root))
    ix.refresh()
    time.sleep(0.02)
    (root / "game" / "project.godot").write_text("[application]\n")
    (root / "game" / "a.gd").write_text("extends Node\nfunc a():\n\treturn\n")
    ix.update_paths([str(root / "game" / "a.gd")])
    ix.refresh()
    linked = {r["file"] for r in ix.symbols("s.kind = 'resource'", [])}
    assert linked == {"game/a.gd", "game/b.gd"}  # b.gd was not edited


# 3 [P2] file symlinks are not followed
def test_file_symlinks_not_indexed(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "mod.py").write_text("def outside_fn():\n    pass\n")
    root = _mk(tmp_path / "repo", {"a.py": "def inside():\n    pass\n"})
    os.symlink(outside / "mod.py", root / "link.py")
    ix = Index(str(root))
    ix.refresh()
    assert ix.symbols("s.name = ?", ["inside"])
    assert not ix.symbols("s.name = ?", ["outside_fn"])


# 4 [P2] never chmod the target of a symlinked .privrepomap
def test_symlinked_index_dir_not_chmodded(tmp_path):
    shared = tmp_path / "shared"
    shared.mkdir()
    os.chmod(shared, 0o755)
    root = _mk(tmp_path / "repo", {"a.py": "x = 1\n"})
    os.symlink(shared, root / ".privrepomap")
    with pytest.raises(RuntimeError, match="symlink"):
        Index(str(root))
    assert shared.stat().st_mode & 0o777 == 0o755


# 5 [P2] a file skipped for size/binary becomes indexable after an in-place edit
def test_skipped_file_becomes_indexable(tmp_path, monkeypatch):
    monkeypatch.setattr(filescan, "MAX_FILE_BYTES", 60)
    root = _mk(tmp_path, {"a.py": "def a():\n    pass\n",
                          "big.py": "def later_small():\n    pass\n" + "#" * 200 + "\n",
                          "bin.py": b"def was_binary():\n    pass\n\x00\n"})
    ix = Index(str(root))
    ix.refresh()
    assert not ix.symbols("s.name IN ('later_small', 'was_binary')", [])
    for name, text in (("big.py", "def later_small():\n    pass\n"),
                       ("bin.py", "def was_binary():\n    pass\n")):
        p = root / name
        with open(p, "r+b") as fh:  # rewrite in place: directory mtime unchanged
            fh.truncate(0)
            fh.write(text.encode())
        _bump(p)
    ix.refresh()
    assert ix.symbols("s.name = ?", ["later_small"])
    assert ix.symbols("s.name = ?", ["was_binary"])


# 6 [P2] compiled queries are invalidated when the .scm changes
def test_edited_query_recompiled_in_process(tmp_path, monkeypatch):
    qdir = tmp_path / "queries"
    shutil.copytree(REPO / "src/privrepomap/queries", qdir)
    monkeypatch.setenv("PRIVREPOMAP_QUERIES", str(qdir))
    monkeypatch.setattr(extract, "_PARSER_QUERY_CACHE", {})
    root = _mk(tmp_path / "repo", {"c.py": "SOME_CONST = 1\n"})
    ix = Index(str(root))
    ix.refresh()
    assert ix.symbols("s.name = ?", ["SOME_CONST"])
    scm = qdir / "tree-sitter-language-pack" / "python-tags.scm"
    text = scm.read_text()
    kept = [ln for ln in text.splitlines() if "definition.constant" not in ln]
    scm.write_text("\n".join(kept) + "\n")
    _bump(scm)
    ix.refresh()
    assert not ix.symbols("s.name = ?", ["SOME_CONST"])


# 7 [P2] find honors Type.member
def test_find_qualified(tmp_path, capsys):
    root = shutil.copytree(FIXTURES / "gdscript", tmp_path / "g")
    (root / ".git").mkdir()
    for extra in ([], ["--exact"]):
        _, out = _q(capsys, "find", "Player.take_damage", *extra, "--json", "--root", str(root))
        rows = json.loads(out)
        assert [(r["container"], r["name"]) for r in rows] == [("Player", "take_damage")]


# 8 [P2] find filters/ranks before the candidate cap
def test_find_kind_filter_not_starved_by_cap(tmp_path, capsys):
    body = "".join(f"def common_{i}():\n    pass\n" for i in range(5100))
    root = _mk(tmp_path, {"many.py": body, "zz.py": "class common:\n    pass\n"})
    _, out = _q(capsys, "find", "common", "--kind", "class", "--json", "--root", str(root))
    assert [r["name"] for r in json.loads(out)] == ["common"]
    _, out = _q(capsys, "find", "common", "-n", "1", "--json", "--root", str(root))
    assert json.loads(out)[0]["name"] == "common"


# 9 [P2] --json output on no-match paths is JSON
def test_json_on_no_match(tmp_path, capsys):
    root = shutil.copytree(FIXTURES / "gdscript", tmp_path / "g")
    (root / ".git").mkdir()
    for argv in (["callees", "nosuch_fn"], ["context", "nosuch_fn"], ["outline", "nosuch.gd"]):
        rc, out = _q(capsys, *argv, "--json", "--root", str(root))
        assert rc == 1
        json.loads(out)


# 10 [P2] Swift qualified types: only the target type counts
def test_swift_qualified_inheritance_and_extension(tmp_path, capsys):
    root = _mk(tmp_path, {"q.swift": "class Child: Outer.Base {}\nextension Outer.Inner {}\n"})
    _, out = _q(capsys, "impls", "Outer", "--json", "--root", str(root))
    assert json.loads(out) == []
    _, out = _q(capsys, "impls", "Base", "--json", "--root", str(root))
    assert [r["type"] for r in json.loads(out)] == ["Child"]
    ix = Index(str(root))
    exts = {n for (n,) in ix.conn.execute("SELECT name FROM symbols WHERE kind='extension'")}
    assert exts == {"Inner"}


# 11 [P2] self.emit_signal("x") and emit_signal(&"x")
def test_gdscript_receiver_and_stringname_signals(tmp_path, capsys):
    root = _mk(tmp_path, {"s.gd": (
        "extends Node\nsignal died\n"
        "func f():\n\tself.emit_signal(\"died\")\n\temit_signal(&\"died\")\n"
        "\tself.connect(\"died\", f)\n")})
    _, out = _q(capsys, "callers", "died", "--json", "--root", str(root))
    kinds = sorted(r["kind"] for r in json.loads(out))
    assert kinds == ["connect", "emit", "emit"]


# 12 [P2] const run = function worker() {...}: calls belong to run
def test_js_named_function_expression(tmp_path, capsys):
    root = _mk(tmp_path, {"r.js": "const run = function worker() { helper(); };\nfunction helper() {}\n"})
    _, out = _q(capsys, "callees", "run", "--json", "--root", str(root))
    assert {c["name"] for c in json.loads(out)[0]["callees"]} == {"helper"}


# 13 [P3] aliased from-imports
def test_python_aliased_import(tmp_path, capsys):
    root = _mk(tmp_path, {"m.py": "from pkg import target as alias\n"})
    _, out = _q(capsys, "refs", "target", "--kind", "import", "--json", "--root", str(root))
    assert [r["file"] for r in json.loads(out)] == ["m.py"]


# 14 [P3] nested functions keep lexical ownership
def test_nested_function_scope(tmp_path, capsys):
    root = _mk(tmp_path, {"n.py": (
        "class A:\n"
        "    def m(self):\n"
        "        def m():\n"
        "            inner_only()\n"
        "        outer_only()\n")})
    _, out = _q(capsys, "callees", "A.m", "--json", "--root", str(root))
    res = json.loads(out)
    outer = [r for r in res if r["def"] == "n.py:2"][0]
    assert {c["name"] for c in outer["callees"]} == {"outer_only"}
    ix = Index(str(root))
    kinds = sorted(k for (k,) in ix.conn.execute("SELECT kind FROM symbols WHERE name='m'"))
    assert kinds == ["function", "method"]


# 15 [P3] JSON serialization is not re-redacted across fields
def test_json_out_does_not_merge_rows(capsys):
    rows = [{"text": "-----BEGIN RSA PRIVATE KEY-----"}, {"text": "middle"},
            {"text": "-----END RSA PRIVATE KEY-----"}]
    query._json_out(rows)
    assert len(json.loads(capsys.readouterr().out)) == 3


# 16 [P3] ':' in a filename does not break text context
def test_context_with_colon_in_filename(tmp_path, capsys):
    root = _mk(tmp_path, {"a:b.py": "def colon_fn():\n    return 1\n"})
    rc, out = _q(capsys, "context", "colon_fn", "--root", str(root))
    assert rc == 0 and "return 1" in out


# 17 [P3] bridge stops waiting once the launched Godot exits
def test_bridge_gives_up_when_godot_exits(tmp_path):
    proj = tmp_path / "game"
    proj.mkdir()
    (proj / "project.godot").write_text("[application]\n")
    bridge = REPO / "claude-plugins" / "godot-lsp" / "bin" / "godot_lsp_bridge.py"
    env = dict(os.environ, GODOT_LSP_PORT="6998", GODOT_LSP_AUTOSTART="1",
               GODOT_BIN="/usr/bin/true", CLAUDE_PROJECT_DIR=str(proj))
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}).encode()
    exit_ = json.dumps({"jsonrpc": "2.0", "method": "exit"}).encode()
    payload = b"".join(b"Content-Length: %d\r\n\r\n" % len(b) + b for b in (body, exit_))
    t = time.time()
    p = subprocess.run([sys.executable, str(bridge)], input=payload, capture_output=True,
                       env=env, timeout=60)
    assert b'"id": 1' in p.stdout
    assert time.time() - t < 10


# 18 [P3] benchmark ignores hits/timings from failed runs
def test_bench_measure_skips_failed_runs():
    spec = importlib.util.spec_from_file_location("run_bench", REPO / "bench" / "run_bench.py")
    rb = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rb)
    samples, hits, failures = rb._measure(["sh", "-c", "exit 3"], None, 2, (0,))
    assert samples == [] and hits is None and failures == 2
    samples, hits, failures = rb._measure(["sh", "-c", "echo a:1"], None, 2, (0,))
    assert len(samples) == 2 and hits == 1 and failures == 0

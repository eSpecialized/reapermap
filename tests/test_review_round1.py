"""Regression tests for code-review findings (Codex review, round 1).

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

from privrepomap import extract, filescan, query
from privrepomap.index import Index, find_root

REPO = Path(__file__).resolve().parents[1]
FIXTURES = REPO / "tests" / "fixtures" / "languages"


def _mk(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    (root / ".git").mkdir(exist_ok=True)
    return root


def _q(capsys, *argv):
    rc = query.main(list(argv))
    out = capsys.readouterr().out
    return rc, out


def _bump(path: Path) -> None:
    st = path.stat()
    os.utime(path, (st.st_atime, st.st_mtime + 5))


# 1 [P1] redaction of JSON fields and multi-line source blocks
def test_json_and_multiline_output_is_redacted(tmp_path, capsys):
    pem_body = "MIIEowIBAAKCAQEAzQ1234567890abcdefghijklmnop"
    root = _mk(tmp_path, {"cfg.py": (
        "def creds():\n"
        '    password = "hunter2hunter2xyz"\n'
        "    return password\n\n"
        "def key():\n"
        '    return """-----BEGIN RSA PRIVATE KEY-----\n'
        f"{pem_body}\n"
        '-----END RSA PRIVATE KEY-----"""\n')})
    _, out = _q(capsys, "refs", "password", "--json", "--root", str(root))
    _, out2 = _q(capsys, "context", "creds", "--json", "--root", str(root))
    _, out3 = _q(capsys, "context", "key", "--root", str(root))
    assert "hunter2hunter2xyz" not in out + out2
    assert pem_body not in out3


# 2 [P2] index is owner-only
def test_index_files_are_owner_only(tmp_path):
    root = _mk(tmp_path, {"a.py": "def f():\n    pass\n"})
    old = os.umask(0o022)
    try:
        ix = Index(str(root))
        ix.refresh()
    finally:
        os.umask(old)
    d = root / ".privrepomap"
    assert d.stat().st_mode & 0o077 == 0
    assert (d / "index.db").stat().st_mode & 0o077 == 0


# 3 [P2] nearest repository wins
def test_find_root_prefers_nearest_repo(tmp_path):
    outer = _mk(tmp_path / "outer", {"a.py": "x = 1\n"})
    (outer / ".privrepomap").mkdir()
    (outer / ".privrepomap" / "index.db").write_bytes(b"")
    inner = _mk(outer / "sub" / "inner", {"b.py": "y = 2\n"})
    assert find_root(str(inner)) == inner.resolve()


# 4 [P2] edit hook must not hide sibling additions
def test_update_paths_does_not_mask_new_siblings(tmp_path):
    root = _mk(tmp_path, {"pkg/a.py": "def a():\n    pass\n"})
    ix = Index(str(root))
    ix.refresh()
    time.sleep(0.02)
    (root / "pkg" / "b.py").write_text("def b_new():\n    pass\n")  # e.g. a build step
    (root / "pkg" / "a.py").write_text("def a():\n    return 1\n")
    ix.update_paths([str(root / "pkg" / "a.py")])
    ix.refresh()
    assert ix.symbols("s.name = ?", ["b_new"])


# 5 [P2] adding project.godot re-derives res:// links of unchanged scripts
def test_added_godot_project_relinks_scripts(tmp_path):
    root = _mk(tmp_path, {"game/player.gd": "extends Node\nfunc f():\n\tpass\n"})
    ix = Index(str(root))
    ix.refresh()
    assert not ix.symbols("s.kind = 'resource'", [])
    (root / "game" / "project.godot").write_text("[application]\n")
    ix.refresh()
    assert ix.symbols("s.kind = 'resource'", [])


# 6 [P2] incomplete files are retried once their grammar is installed
def test_incomplete_files_retried_after_grammar_install(tmp_path, monkeypatch):
    from privrepomap import index as index_mod

    root = _mk(tmp_path, {"a.py": "def later():\n    pass\n"})
    cache = tmp_path / "grammar-cache"
    cache.mkdir()
    (cache / "swift.so").write_bytes(b"")
    monkeypatch.setattr(index_mod, "_grammar_cache_stamp",
                        lambda: index_mod._dir_stamp(str(cache)))
    real = extract._parser_and_query

    def missing(lang):
        raise extract.GrammarNotInstalled(lang)

    monkeypatch.setattr(extract, "_parser_and_query", missing)
    ix = Index(str(root))
    ix.refresh()
    assert not ix.symbols("s.name = ?", ["later"])
    monkeypatch.setattr(extract, "_parser_and_query", real)
    ix.refresh()  # warm query, grammar cache unchanged: no retry yet
    assert not ix.symbols("s.name = ?", ["later"])
    time.sleep(0.01)
    (cache / "python.so").write_bytes(b"")  # privrepomap-fetch-grammars python
    ix.refresh()  # warm query, nothing in the repo changed
    assert ix.symbols("s.name = ?", ["later"])


# 7 [P2] extractor/query changes invalidate a warm index
def test_warm_refresh_detects_extractor_change(tmp_path, monkeypatch):
    root = _mk(tmp_path, {"a.py": "def f():\n    pass\n"})
    ix = Index(str(root))
    ix.refresh()
    monkeypatch.setattr(extract, "EXTRACTOR_VERSION", extract.EXTRACTOR_VERSION + 1000)
    assert ix.refresh()["parsed"] == 1


# 8 [P2] a file that becomes ineligible (size cap) is dropped
def test_oversized_file_is_dropped(tmp_path, monkeypatch):
    root = _mk(tmp_path, {"a.py": "def keep():\n    pass\n", "big.py": "def huge():\n    pass\n"})
    ix = Index(str(root))
    ix.refresh()
    monkeypatch.setattr(filescan, "MAX_FILE_BYTES", 30)
    big = root / "big.py"
    big.write_text("def huge():\n    pass\n" + "# pad\n" * 20)
    _bump(big)
    ix.refresh()
    assert not ix.symbols("s.name = ?", ["huge"])


# 9 [P2] one broken query does not abort the refresh
def test_query_failure_isolated(tmp_path, monkeypatch):
    root = _mk(tmp_path, {"a.py": "def py_ok():\n    pass\n", "b.js": "function jsf() {}\n"})
    real = extract._parser_and_query

    def broken(lang):
        if lang == "javascript":
            raise RuntimeError("Invalid node type")
        return real(lang)

    monkeypatch.setattr(extract, "_parser_and_query", broken)
    ix = Index(str(root))
    ix.refresh()
    assert ix.symbols("s.name = ?", ["py_ok"])


# 10 [P2] impact of a res:// file stays inside its Godot project
def test_impact_res_paths_scoped_to_project(tmp_path, capsys):
    files = {}
    for p in ("a", "b"):
        files[f"{p}/project.godot"] = "[application]\n"
        files[f"{p}/shared.gd"] = "extends Node\n"
        files[f"{p}/user.gd"] = 'extends Node\nconst S = preload("res://shared.gd")\n'
    root = _mk(tmp_path, files)
    _, out = _q(capsys, "impact", "a/shared.gd", "--json", "--root", str(root))
    assert [r["file"] for r in json.loads(out)] == ["a/user.gd"]


# 11 [P2] callees use scope, not just the line range
def test_callees_exclude_nested_function_calls(tmp_path, capsys):
    root = _mk(tmp_path, {"n.py": (
        "def outer():\n"
        "    def inner():\n"
        "        only_inner()\n"
        "    only_outer()\n")})
    _, out = _q(capsys, "callees", "outer", "--json", "--root", str(root))
    names = {c["name"] for c in json.loads(out)[0]["callees"]}
    assert names == {"only_outer"}


# 12 [P2] bare GDScript arguments are not calls (callbacks still are)
def test_gdscript_arguments_are_not_calls(tmp_path, capsys):
    root = _mk(tmp_path, {"g.gd": (
        "extends Node\n"
        "var value := 1\n"
        "func target(x):\n\tpass\n"
        "func _finish():\n\tpass\n"
        "func f():\n"
        "\ttarget(value)\n"
        "\tcreate_tween().tween_callback(_finish)\n")})
    _, out = _q(capsys, "callers", "value", "--json", "--root", str(root))
    assert json.loads(out) == []
    _, out = _q(capsys, "callees", "f", "--json", "--root", str(root))
    assert "value" not in {c["name"] for c in json.loads(out)[0]["callees"]}
    _, out = _q(capsys, "callers", "_finish", "--json", "--root", str(root))
    assert len(json.loads(out)) == 1


# 13 [P2] a Type.member qualifier on refs/callers is not silently dropped
def test_qualifier_on_refs_is_reported(tmp_path, capsys):
    root = shutil.copytree(FIXTURES / "gdscript", tmp_path / "g")
    (root / ".git").mkdir()
    rc = query.main(["callers", "Player._ready", "--root", str(root)])
    cap = capsys.readouterr()
    assert rc == 0
    assert "qualifier 'Player.' ignored" in cap.err


# 14 [P2] --json output is a single valid JSON document
def test_json_flag_always_valid(tmp_path, capsys):
    root = shutil.copytree(FIXTURES / "gdscript", tmp_path / "g")
    (root / ".git").mkdir()
    for argv in (["outline", "actors/player.gd"], ["index"], ["map", "--map-tokens", "512"]):
        _, out = _q(capsys, *argv, "--json", "--root", str(root))
        json.loads(out)


# 15 [P2] --json honors -n
def test_json_respects_limit(tmp_path, capsys):
    root = shutil.copytree(FIXTURES / "gdscript", tmp_path / "g")
    (root / ".git").mkdir()
    _, full = _q(capsys, "refs", "take_damage", "--json", "--root", str(root))
    assert len(json.loads(full)) > 1
    _, out = _q(capsys, "refs", "take_damage", "--json", "-n", "1", "--root", str(root))
    assert len(json.loads(out)) == 1


# 16 [P3] extends Outer.Inner inherits only Inner
def test_qualified_extends_is_one_target(tmp_path, capsys):
    root = _mk(tmp_path, {"o.gd": "class_name Outer\nclass Inner:\n\tpass\n",
                          "s.gd": "class_name Sub\nextends Outer.Inner\n"})
    _, out = _q(capsys, "impls", "Outer", "--json", "--root", str(root))
    assert json.loads(out) == []
    _, out = _q(capsys, "impls", "Inner", "--json", "--root", str(root))
    assert [r["type"] for r in json.loads(out)] == ["Sub"]


# 17 [P3] inner-class _init is a constructor
def test_inner_class_init_is_constructor(tmp_path):
    syms, _refs, _ = extract.extract("x.gd", "x.gd",
                                     "class_name A\nclass B:\n\tfunc _init():\n\t\tpass\n", "gdscript")
    assert ("_init", "constructor") in {(s.name, s.kind) for s in syms}


# 18 [P3] benchmark counts result rows, not status lines, and flags failures
def test_bench_counts_rows_not_status_lines():
    spec = importlib.util.spec_from_file_location("run_bench", REPO / "bench" / "run_bench.py")
    rb = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rb)
    _ms, hits, rc = rb._time(["sh", "-c", "echo '(no results)'"])
    assert hits == 0
    _ms, hits, rc = rb._time(["sh", "-c", "printf 'a:1\\nb:2\\n... 9 more (use -n 11)\\n'"])
    assert hits == 2


# 19 [P3] bridge falls back to the stub when Godot cannot be launched
def test_bridge_stub_when_autostart_fails(tmp_path):
    proj = tmp_path / "game"
    proj.mkdir()
    (proj / "project.godot").write_text("[application]\n")
    bridge = REPO / "claude-plugins" / "godot-lsp" / "bin" / "godot_lsp_bridge.py"
    env = dict(os.environ, GODOT_LSP_PORT="6999", GODOT_LSP_AUTOSTART="1",
               GODOT_BIN=str(tmp_path / "missing-godot"), CLAUDE_PROJECT_DIR=str(proj))
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}).encode()
    exit_ = json.dumps({"jsonrpc": "2.0", "method": "exit"}).encode()
    payload = b"".join(b"Content-Length: %d\r\n\r\n" % len(b) + b for b in (body, exit_))
    p = subprocess.run([sys.executable, str(bridge)], input=payload, capture_output=True,
                       env=env, timeout=30)
    assert b'"id": 1' in p.stdout, p.stderr.decode()

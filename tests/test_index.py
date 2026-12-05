"""Persistent index + navigation CLI: Swift, GDScript, incremental refresh."""

from __future__ import annotations

import json
import os
import shutil
import time
from pathlib import Path

from privrepomap import query
from privrepomap.index import Index

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "languages"


def _copy(tmp_path: Path, lang: str) -> Path:
    dst = tmp_path / lang
    shutil.copytree(FIXTURES / lang, dst)
    (dst / ".git").mkdir()  # make it a root for find_root()
    return dst


def _run(capsys, *argv) -> str:
    rc = query.main(list(argv))
    out = capsys.readouterr().out
    assert rc == 0, out
    return out


def _json(capsys, *argv):
    return json.loads(_run(capsys, *argv, "--json"))


# ---- Swift --------------------------------------------------------------------

def test_swift_kinds_and_containers(tmp_path):
    root = _copy(tmp_path, "swift")
    ix = Index(str(root))
    ix.refresh()
    kinds = {(n, k) for n, k in ix.conn.execute("SELECT name, kind FROM symbols")}
    for expected in [("Shape", "class"), ("Point", "struct"), ("Direction", "enum"),
                     ("Counter", "actor"), ("Drawable", "protocol"), ("Point", "extension"),
                     ("Coord", "typealias"), ("north", "case"), ("init", "constructor"),
                     ("makeCircle", "function"), ("render", "method"), ("name", "property")]:
        assert expected in kinds, expected
    # function locals are not properties
    assert ("local", "property") not in kinds and ("c", "property") not in kinds
    containers = dict(ix.conn.execute(
        "SELECT name, container FROM symbols WHERE name IN ('render', 'increment', 'origin')"))
    assert containers == {"render": "Shape", "increment": "Counter", "origin": "Point"}


def test_swift_callers_impls_callees(tmp_path, capsys):
    root = _copy(tmp_path, "swift")
    callers = _json(capsys, "callers", "render", "--root", str(root))
    assert [(c["scope"], c["kind"]) for c in callers] == [("Shape.draw", "call")]

    impls = {r["type"] for r in _json(capsys, "impls", "Drawable", "--root", str(root))}
    assert {"Shape", "Point", "Circle"} <= impls  # Circle via Shape (transitive)

    callees = _json(capsys, "callees", "Shape.draw", "--root", str(root))
    names = {c["name"] for c in callees[0]["callees"]}
    assert {"render", "log"} <= names
    log = next(c for c in callees[0]["callees"] if c["name"] == "log")
    assert log["targets"][0].startswith("Logger.swift:")


# ---- GDScript / Godot ----------------------------------------------------------

def test_gdscript_signals_autoload_and_scenes(tmp_path, capsys):
    root = _copy(tmp_path, "gdscript")
    r = str(root)
    died = _json(capsys, "callers", "died", "--root", r)
    assert {c["kind"] for c in died} == {"emit", "connect"}
    assert {c["scope"] for c in died} == {"Player.take_damage", "Player._ready"}

    score = {(c["kind"], c["file"]) for c in _json(capsys, "callers", "score_changed", "--root", r)}
    assert ("emit", "autoload/events.gd") in score  # .emit() and emit_signal("...")
    assert ("connect", "actors/player.gd") in score

    # Scene [connection] wires the handler; it counts as a caller.
    handler = _json(capsys, "callers", "_on_button_pressed", "--root", r)
    assert any(c["file"] == "scenes/main.tscn" and c["kind"] == "connect" for c in handler)

    # Autoload name resolves to its script.
    events = _json(capsys, "find", "Events", "--exact", "--root", r)
    assert events[0]["kind"] == "autoload" and events[0]["file"] == "autoload/events.gd"

    # res:// users of a script: preload in player.gd.
    users = {u["file"] for u in _json(capsys, "refs", "res://actors/fx.gd", "--root", r)}
    assert users == {"actors/player.gd"}

    made = _json(capsys, "callers", "Player", "--root", r)
    assert [(c["file"], c["scope"]) for c in made] == [("actors/fx.gd", "make")]

    impls = {i["type"] for i in _json(capsys, "impls", "CharacterBody2D", "--root", r)}
    assert {"Player", "Enemy"} <= impls


def test_outline_and_context(tmp_path, capsys):
    root = _copy(tmp_path, "gdscript")
    out = _run(capsys, "outline", "actors/player.gd", "--root", str(root))
    assert "signal" in out and "take_damage" in out
    assert " resource " not in out  # synthetic res:// file symbols are hidden
    ctx = _run(capsys, "context", "Player.take_damage", "--root", str(root))
    assert "func take_damage(amount: int) -> void:" in ctx
    assert "-- callers" in ctx and "Player._on_button_pressed" in ctx


def test_impact_of_file(tmp_path, capsys):
    root = _copy(tmp_path, "gdscript")
    rows = _json(capsys, "impact", "actors/fx.gd", "--root", str(root))
    assert [r["file"] for r in rows] == ["actors/player.gd"]


# ---- incremental refresh -------------------------------------------------------

def _bump(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8")
    st = path.stat()
    os.utime(path, (st.st_atime, st.st_mtime + 2))


def test_incremental_refresh(tmp_path):
    root = _copy(tmp_path, "python")
    ix = Index(str(root))
    first = ix.refresh()
    assert first["full"] and first["parsed"] == 1
    assert ix.refresh()["parsed"] == 0  # warm: nothing to do, no walk

    _bump(root / "shapes.py", (root / "shapes.py").read_text() + "\ndef extra():\n    pass\n")
    st = ix.refresh()
    assert st["parsed"] == 1 and not st["full"]
    assert ix.symbols("s.name = ?", ["extra"])

    sub = root / "pkg"
    sub.mkdir()
    (sub / "more.py").write_text("def more():\n    pass\n", encoding="utf-8")
    time.sleep(0.01)
    st = ix.refresh()
    assert st["full"] and st["parsed"] == 1
    assert ix.symbols("s.name = ?", ["more"])

    (sub / "more.py").unlink()
    st = ix.refresh()
    assert st["removed"] == 1
    assert not ix.symbols("s.name = ?", ["more"])


def test_update_paths_hook_path(tmp_path):
    root = _copy(tmp_path, "python")
    ix = Index(str(root))
    ix.refresh()
    new = root / "added.py"
    new.write_text("def added_fn():\n    helper(1)\n", encoding="utf-8")
    assert ix.update_paths([str(new)]) == 1
    assert ix.symbols("s.name = ?", ["added_fn"])
    # the hook recorded the directory change: next query is not a full rescan
    assert ix.refresh()["full"] is False


def test_secrets_and_ignored_files_never_indexed(fixture_repo):
    ix = Index(str(fixture_repo))
    ix.refresh()
    paths = {p for (p,) in ix.conn.execute("SELECT path FROM files")}
    assert paths == {"main.py", "utils.py", "config.py"}
    assert (fixture_repo / ".privrepomap" / ".gitignore").read_text().strip().endswith("*")


def test_query_output_is_redacted(fixture_repo, capsys):
    out = _run(capsys, "refs", "aws_key", "--root", str(fixture_repo))
    out += _run(capsys, "context", "load", "--root", str(fixture_repo))
    assert "load" in out
    assert "AKIAIOSFODNN7EXAMPLE" not in out


def test_index_rebuilds_when_extractor_changes(tmp_path, monkeypatch):
    root = _copy(tmp_path, "python")
    ix = Index(str(root))
    ix.refresh()
    from privrepomap import extract

    monkeypatch.setattr(extract, "EXTRACTOR_VERSION", extract.EXTRACTOR_VERSION + 100)
    st = ix.refresh(full=True)
    assert st["parsed"] == 1  # fingerprint changed -> everything re-parsed


def test_map_subcommand_uses_index(tmp_path, capsys):
    root = _copy(tmp_path, "gdscript")
    out = _run(capsys, "map", "--root", str(root), "--map-tokens", "1024")
    assert "player.gd" in out
    assert not (root / ".repomap.tags.cache.v3").exists()


def test_entry_routes_subcommands_without_heavy_imports(tmp_path):
    import subprocess
    import sys

    root = _copy(tmp_path, "python")
    code = ("import sys; from privrepomap.entry import main; main(['find','helper','--root',%r]);"
            "bad=[m for m in ('networkx','grep_ast.grep_ast','fastmcp') if m in sys.modules];"
            "print('HEAVY', bad)" % str(root))
    subprocess.run([sys.executable, "-c", code], check=True, capture_output=True)  # warm
    out = subprocess.run([sys.executable, "-c", code], check=True, capture_output=True,
                         text=True).stdout
    assert "shapes.py" in out
    assert "HEAVY []" in out
    setup = ("import sys; from privrepomap.entry import main; main(['setup','--check']);"
             "bad=[m for m in ('networkx','grep_ast.grep_ast','fastmcp') if m in sys.modules];"
             "print('HEAVY', bad)")
    out = subprocess.run([sys.executable, "-c", setup], capture_output=True, text=True).stdout
    assert "privrepomap" in out and "HEAVY []" in out

"""bench/golden.py: the no-regression check must not pass by accident."""

import importlib.util
import json
from pathlib import Path

import pytest

_PATH = Path(__file__).resolve().parents[1] / "bench" / "golden.py"
_spec = importlib.util.spec_from_file_location("golden", _PATH)
golden = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(golden)


def test_diff_counts_duplicate_rows():
    row = ["a.py", "f", "call", 3, "g", "f(); f()"]
    gone, new = golden._diff_list([row, row], [row])
    assert len(gone) == 1 and new == []


def _capture(d: Path, name: str, queries: dict) -> None:
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{name}.json").write_text(json.dumps({
        "db": {"files": [], "symbols": [], "refs": []}, "queries": queries, "search": {},
        "map_index": "", "map_cli": "", "index": {}, "index_ms": 0, "versions": {}}))


def test_diff_fails_on_empty_or_mismatched_captures(tmp_path):
    before, after = tmp_path / "b", tmp_path / "a"
    before.mkdir()
    after.mkdir()
    assert golden.main(["diff", str(before), str(after)]) != 0
    _capture(before, "r1", {})
    _capture(after, "r1", {})
    assert golden.main(["diff", str(before), str(after)]) == 0
    _capture(after, "r2", {})
    assert golden.main(["diff", str(before), str(after)]) != 0


def test_diff_sees_queries_only_in_after(tmp_path):
    _capture(tmp_path / "b", "r1", {})
    _capture(tmp_path / "a", "r1", {"find x": "x.py:1"})
    assert golden.main(["diff", str(tmp_path / "b"), str(tmp_path / "a")]) != 0


def test_capture_fails_when_a_repo_fails(tmp_path):
    # A worker that exits non-zero must make capture exit non-zero.
    import sys

    out = tmp_path / "out"
    out.mkdir()
    (out / "r1.json").write_text("{}")  # stale capture from an earlier run
    # r1 does not exist under the corpus, so the worker fails.
    rc = golden.main(["capture", "--python", sys.executable, "--corpus", str(tmp_path),
                      "--out", str(out), "r1"])
    assert rc == 1
    assert not (out / "r1.json").exists()


def test_dump_db_redacts_source_text(tmp_path):
    import sqlite3

    db = tmp_path / "index.db"
    con = sqlite3.connect(db)
    con.executescript(
        "CREATE TABLE files(id INTEGER, path, lang, godot_root, complete, rank);"
        "CREATE TABLE symbols(file_id, name, kind, line, end_line, container, signature);"
        "CREATE TABLE refs(file_id, name, kind, line, scope, text);"
        "INSERT INTO files VALUES(1,'a.py','python',NULL,1,0.5);")
    secret = "AKIA" + "ABCDEFGHIJKLMNOP"
    con.execute("INSERT INTO symbols VALUES(1,'k','variable',1,1,NULL,?)", (f"k = '{secret}'",))
    con.execute("INSERT INTO refs VALUES(1,'k','call',2,NULL,?)", (f"use('{secret}')",))
    con.commit()
    con.close()
    dumped = json.dumps(golden._dump_db(db))
    if secret in dumped:
        pytest.fail("golden capture kept a secret verbatim")


def test_worktrees_remove_leaves_branch_checkouts_and_changes(tmp_path):
    import subprocess

    src = tmp_path / "src" / "r1"
    src.mkdir(parents=True)
    git = ["git", "-c", "user.email=t@t", "-c", "user.name=t"]
    subprocess.run([*git, "init", "-q", "-b", "main", str(src)], check=True)
    (src / "a.txt").write_text("a")
    subprocess.run([*git, "-C", str(src), "add", "."], check=True)
    subprocess.run([*git, "-C", str(src), "commit", "-qm", "a"], check=True)
    dest = tmp_path / "wt"
    subprocess.run(["git", "-C", str(src), "worktree", "add", "-q", "-b", "work",
                    str(dest / "r1")], check=True)
    golden.main(["worktrees", "remove", "--src", str(src.parent), "--dest", str(dest), "r1"])
    assert (dest / "r1").exists()  # on a branch: not the benchmark's

    subprocess.run(["git", "-C", str(src), "worktree", "remove", str(dest / "r1")], check=True)
    golden.main(["worktrees", "add", "--src", str(src.parent), "--dest", str(dest), "r1"])
    (dest / "r1" / "a.txt").write_text("edited")
    golden.main(["worktrees", "remove", "--src", str(src.parent), "--dest", str(dest), "r1"])
    assert (dest / "r1" / "a.txt").read_text() == "edited"  # dirty: git refuses, no --force
    (dest / "r1" / "a.txt").write_text("a")
    golden.main(["worktrees", "remove", "--src", str(src.parent), "--dest", str(dest), "r1"])
    assert not (dest / "r1").exists()

"""Unit coverage for the Codex plugin's containment checks (also covered by the CI smoke script)."""

import json
import sqlite3

import pytest

from privrepomap import codex, godot
from privrepomap.filescan import find_checkout, find_src_files


def test_find_checkout_accepts_dir_and_file_markers(tmp_path):
    repo = tmp_path / "repo"
    (repo / "a" / "b").mkdir(parents=True)
    (repo / ".git").mkdir()
    assert find_checkout(str(repo / "a" / "b")) == repo.resolve()

    worktree = tmp_path / "wt"
    (worktree / "sub").mkdir(parents=True)
    (worktree / ".git").write_text("gitdir: elsewhere\n")
    assert find_checkout(str(worktree / "sub")) == worktree.resolve()

    assert find_checkout(str(tmp_path / "missing")) is None


def test_find_src_files_skips_symlinks_and_honors_max_files(tmp_path):
    outside = tmp_path / "outside.py"
    outside.write_text("def leak(): pass\n")
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "link.py").symlink_to(outside)
    for name in ("a.py", "b.py", "c.py"):
        (repo / name).write_text("def f(): pass\n")

    found = {p.rsplit("/", 1)[-1] for p in find_src_files(str(repo))}
    assert found == {"a.py", "b.py", "c.py"}
    assert len(find_src_files(str(repo), max_files=2)) == 2


def test_symlinked_gitignore_is_not_read(tmp_path):
    outside = tmp_path / "ignore-all"
    outside.write_text("*.py\n")
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / ".gitignore").symlink_to(outside)
    (repo / "a.py").write_text("def f(): pass\n")
    assert [p.rsplit("/", 1)[-1] for p in find_src_files(str(repo))] == ["a.py"]


def test_godot_project_root_respects_boundary(tmp_path):
    (tmp_path / "project.godot").write_text("")
    repo = tmp_path / "repo"
    (repo / "sub").mkdir(parents=True)
    script = repo / "sub" / "x.gd"
    script.write_text("extends Node\n")

    assert godot.find_project_root(str(script)) == str(tmp_path)
    assert godot.find_project_root(str(script), boundary=repo) is None

    outside = tmp_path / "elsewhere.godot"
    outside.write_text("")
    (repo / "project.godot").symlink_to(outside)
    assert godot.find_project_root(str(script), boundary=repo) is None


def test_read_bound_checkout_rejects_bad_bindings(tmp_path):
    binding = tmp_path / "c.json"
    assert codex.read_bound_checkout(binding) is None
    binding.write_text("not json")
    assert codex.read_bound_checkout(binding) is None
    binding.write_text(json.dumps("relative/path"))
    assert codex.read_bound_checkout(binding) is None
    binding.write_text(json.dumps(str(tmp_path)))
    assert codex.read_bound_checkout(binding) == tmp_path


def test_startup_context_ignores_symlinked_index(tmp_path):
    real = tmp_path / "real.db"
    sqlite3.connect(real).close()
    (tmp_path / ".privrepomap").mkdir()
    (tmp_path / ".privrepomap" / "index.db").symlink_to(real)
    assert codex._startup_context(tmp_path) == {}


def test_missing_grammar_warning_is_shown_once(tmp_path):
    from privrepomap.index import Index

    (tmp_path / ".git").mkdir()
    ix = Index(str(tmp_path))
    try:
        assert ix.note_missing_grammars(["go"]) is True
        assert ix.note_missing_grammars(["go"]) is False
        assert ix.note_missing_grammars(["go", "rust"]) is True
        assert ix.note_missing_grammars([]) is False
    finally:
        ix.close()

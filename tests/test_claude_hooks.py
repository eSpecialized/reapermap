"""Claude Code hooks + installer."""

from __future__ import annotations

import io
import json
import shutil
from pathlib import Path

from privrepomap import claude
from privrepomap.index import Index

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "languages"


def _repo(tmp_path: Path) -> Path:
    root = tmp_path / "game"
    shutil.copytree(FIXTURES / "gdscript", root)
    (root / ".git").mkdir()
    return root


def test_install_merges_and_is_idempotent(tmp_path):
    root = _repo(tmp_path)
    settings = root / ".claude" / "settings.json"
    settings.parent.mkdir()
    existing = {"permissions": {"allow": ["Bash(ls:*)"]},
                "hooks": {"PostToolUse": [{"matcher": "Write", "hooks": [
                    {"type": "command", "command": "echo mine"}]}]}}
    settings.write_text(json.dumps(existing))
    (root / ".gitignore").write_text(".godot/")

    actions = claude.install(root)
    assert any("indexed" in a for a in actions)
    data = json.loads(settings.read_text())
    assert data["permissions"] == existing["permissions"]
    post = data["hooks"]["PostToolUse"]
    assert {"type": "command", "command": "echo mine"} in post[0]["hooks"]
    assert any(claude.HOOK_MARK in h["command"] for g in post for h in g["hooks"])
    assert any(claude.HOOK_MARK in h["command"]
               for g in data["hooks"]["SessionStart"] for h in g["hooks"])
    gi = (root / ".gitignore").read_text()
    assert gi.startswith(".godot/\n") and ".privrepomap/" in gi
    assert (root / ".claude" / "skills" / "privrepomap" / "SKILL.md").is_file()

    # Second run: nothing changes except re-indexing.
    again = claude.install(root)
    assert [a for a in again if not a.startswith("indexed")] == []
    assert json.loads(settings.read_text()) == data
    assert (root / ".gitignore").read_text().count(".privrepomap/") == 1


def test_hook_commands_fail_soft():
    for cmd in (claude.SESSION_CMD, claude.EDIT_CMD):
        assert cmd.startswith("command -v privrepomap") and cmd.endswith("|| true")


def test_session_start_hook_outputs_context(tmp_path, monkeypatch, capsys):
    root = _repo(tmp_path)
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(root))
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({"cwd": str(root)})))
    assert claude.hook_main(["session-start"]) == 0
    out = json.loads(capsys.readouterr().out)
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert out["hookSpecificOutput"]["hookEventName"] == "SessionStart"
    assert "privrepomap callers" in ctx and "actors/player.gd" in ctx
    assert len(ctx) <= claude.MAX_CONTEXT_CHARS


def test_post_edit_hook_reindexes_file(tmp_path, monkeypatch, capsys):
    root = _repo(tmp_path)
    Index(str(root)).refresh()
    target = root / "actors" / "fx.gd"
    target.write_text("extends Node\n\nfunc brand_new_fn() -> void:\n\tpass\n")
    payload = {"cwd": str(root), "tool_name": "Edit",
               "tool_input": {"file_path": str(target), "old_string": "a", "new_string": "b"}}
    monkeypatch.delenv("CLAUDE_PROJECT_DIR", raising=False)
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload)))
    assert claude.hook_main(["post-edit"]) == 0
    assert capsys.readouterr().out == ""
    assert Index(str(root)).symbols("s.name = ?", ["brand_new_fn"])


def test_post_edit_hook_ignores_garbage(monkeypatch):
    monkeypatch.delenv("CLAUDE_PROJECT_DIR", raising=False)
    monkeypatch.setattr("sys.stdin", io.StringIO("not json"))
    assert claude.hook_main(["post-edit"]) == 0
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({"tool_input": {"file_path": "/nope/x.gd"}})))
    assert claude.hook_main(["post-edit"]) == 0


def test_post_edit_does_not_create_index_when_not_installed(tmp_path, monkeypatch):
    root = _repo(tmp_path)
    payload = {"cwd": str(root), "tool_input": {"file_path": str(root / "actors" / "fx.gd")}}
    monkeypatch.delenv("CLAUDE_PROJECT_DIR", raising=False)
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload)))
    claude.hook_main(["post-edit"])
    assert not (root / ".privrepomap").exists()


def test_plugin_session_start_defers_to_repo_hooks(tmp_path, monkeypatch, capsys):
    root = _repo(tmp_path)
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(root))
    monkeypatch.setattr("sys.stdin", io.StringIO("{}"))
    assert claude.hook_main(["session-start", "--plugin"]) == 0
    assert "additionalContext" in capsys.readouterr().out  # no repo hooks: plugin speaks

    claude.install(root, build=False)
    monkeypatch.setattr("sys.stdin", io.StringIO("{}"))
    assert claude.hook_main(["session-start", "--plugin"]) == 0
    assert capsys.readouterr().out == ""  # repo's own hook will emit the context
    monkeypatch.setattr("sys.stdin", io.StringIO("{}"))
    assert claude.hook_main(["session-start"]) == 0
    assert "additionalContext" in capsys.readouterr().out


def test_plugin_session_start_skips_non_checkouts(tmp_path, monkeypatch, capsys):
    plain = tmp_path / "Downloads"
    shutil.copytree(FIXTURES / "gdscript", plain)  # no .git, no index
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(plain))
    monkeypatch.setattr("sys.stdin", io.StringIO("{}"))
    assert claude.hook_main(["session-start", "--plugin"]) == 0
    assert capsys.readouterr().out == ""
    assert not (plain / ".privrepomap").exists()


def test_plugin_post_edit_defers_to_repo_hooks(tmp_path, monkeypatch):
    root = _repo(tmp_path)
    claude.install(root, build=True)
    (root / ".claude" / "settings.json").rename(root / ".claude" / "settings.local.json")
    assert claude.repo_has_install_hooks(root)
    calls = []
    monkeypatch.setattr(claude.Index, "update_paths", lambda self, p: calls.append(p))
    payload = {"cwd": str(root), "tool_input": {"file_path": str(root / "actors" / "fx.gd")}}
    monkeypatch.delenv("CLAUDE_PROJECT_DIR", raising=False)
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload)))
    assert claude.hook_main(["post-edit", "--plugin"]) == 0
    assert calls == []
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload)))
    assert claude.hook_main(["post-edit"]) == 0
    assert len(calls) == 1

"""`privrepomap setup`: grammar fetch, host MCP registration and the offline --check doctor.

Nothing here touches the network: grammars.fetch and subprocess.run are stubbed.
"""

from __future__ import annotations

import subprocess
import sys

import pytest

from privrepomap import grammars, setupcmd
from privrepomap.entry import SUBCOMMANDS


def _forbid(*_a, **_k):
    raise AssertionError("must not be called")


@pytest.fixture()
def fake_mcp(tmp_path, monkeypatch):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    for name in setupcmd.SCRIPTS:
        exe = bindir / name
        exe.write_text("#!/bin/sh\n")
        exe.chmod(0o755)
    monkeypatch.setenv("PATH", str(bindir))
    return bindir


def test_setup_is_a_fast_path_subcommand():
    assert "setup" in SUBCOMMANDS


def test_default_fetches_verified_languages(monkeypatch, fake_mcp, capsys):
    seen = []
    monkeypatch.setattr(grammars, "fetch", lambda langs: seen.append(list(langs)) or len(langs))
    monkeypatch.setattr(subprocess, "run", _forbid)
    assert setupcmd.main([]) == 0
    assert seen == [sorted(setupcmd.VERIFIED_LANGUAGES)]
    assert "uses the network" in capsys.readouterr().out


def test_explicit_languages_and_no_grammars(monkeypatch, fake_mcp):
    seen = []
    monkeypatch.setattr(grammars, "fetch", lambda langs: seen.append(list(langs)) or len(langs))
    assert setupcmd.main(["swift", "python", "swift"]) == 0
    assert seen == [["python", "swift"]]
    monkeypatch.setattr(grammars, "fetch", _forbid)
    assert setupcmd.main(["--no-grammars"]) == 0


def test_dry_run_and_check_change_nothing(monkeypatch, fake_mcp, capsys):
    monkeypatch.setattr(grammars, "fetch", _forbid)
    monkeypatch.setattr(subprocess, "run", _forbid)
    assert setupcmd.main(["--dry-run", "--claude", "--codex"]) == 0
    out = capsys.readouterr().out
    mcp = str(fake_mcp / "privrepomap-mcp")
    assert f"would run: claude mcp add --scope user privrepomap -- {mcp}" in out
    assert f"would run: codex mcp add privrepomap -- {mcp}" in out
    monkeypatch.setattr(grammars, "installed_languages", lambda: ["python"])
    assert setupcmd.main(["--check"]) == 0
    out = capsys.readouterr().out
    assert "grammars installed: python" in out and "gdscript" in out  # listed as missing
    monkeypatch.setattr(grammars, "installed_languages", lambda: [])
    assert setupcmd.main(["--check"]) == 1


def test_check_runs_with_sockets_blocked(no_network, fake_mcp, monkeypatch, capsys):
    monkeypatch.setattr(grammars, "fetch", _forbid)
    assert setupcmd.main(["--check"]) in (0, 1)  # 1 only when no grammar is installed
    assert "grammars installed:" in capsys.readouterr().out


def test_languages_conflict_with_all_or_no_grammars(fake_mcp):
    for flag in ("--all-grammars", "--no-grammars"):
        with pytest.raises(SystemExit):
            setupcmd.main(["python", flag])


def test_registers_hosts_with_absolute_mcp_path(monkeypatch, fake_mcp, capsys):
    for host in ("claude", "codex"):
        exe = fake_mcp / host
        exe.write_text("#!/bin/sh\n")
        exe.chmod(0o755)
    calls = []

    def fake_run(argv, **kwargs):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0, "", "")

    monkeypatch.setattr(subprocess, "run", fake_run)
    assert setupcmd.main(["--no-grammars", "--claude", "--codex"]) == 0
    mcp = str(fake_mcp / "privrepomap-mcp")
    assert calls == [
        ["claude", "mcp", "add", "--scope", "user", "privrepomap", "--", mcp],
        ["codex", "mcp", "add", "privrepomap", "--", mcp],
    ]


def test_missing_host_prints_manual_command(monkeypatch, fake_mcp, capsys):
    monkeypatch.setattr(subprocess, "run", _forbid)
    assert setupcmd.main(["--no-grammars", "--codex"]) == 0
    out = capsys.readouterr().out
    assert "codex CLI not found" in out and "codex mcp add privrepomap --" in out


def test_failed_registration_reports_and_returns_1(monkeypatch, fake_mcp, capsys):
    exe = fake_mcp / "claude"
    exe.write_text("#!/bin/sh\n")
    exe.chmod(0o755)
    monkeypatch.setattr(subprocess, "run", lambda argv, **k: subprocess.CompletedProcess(
        argv, 1, "", "already exists"))
    assert setupcmd.main(["--no-grammars", "--claude"]) == 1
    assert "already exists" in capsys.readouterr().out


def test_resolve_script_falls_back_to_interpreter_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    venv_bin = tmp_path / "venv" / "bin"
    venv_bin.mkdir(parents=True)
    (venv_bin / "privrepomap-mcp").write_text("")
    monkeypatch.setattr(sys, "executable", str(venv_bin / "python"))
    assert setupcmd.resolve_script("privrepomap-mcp") == str(venv_bin / "privrepomap-mcp")
    assert setupcmd.resolve_script("nope") is None


def test_check_points_at_grammars_from_an_older_pack(tmp_path, monkeypatch):
    from privrepomap import grammars, setupcmd

    old = tmp_path / "v1.29.0" / "libs"
    old.mkdir(parents=True)
    (old / "libtree_sitter_python.dylib").write_bytes(b"")
    new = tmp_path / "v2.2.0" / "libs"
    new.mkdir(parents=True)
    other = tmp_path / "not-a-pack" / "deep"
    other.mkdir(parents=True)
    (other / "libfoo.dylib").write_bytes(b"")
    monkeypatch.setattr(grammars, "installed_languages", lambda: [])
    monkeypatch.setattr(setupcmd, "_cache_dir", lambda: str(new))
    lines = []
    setupcmd.check(out=lines.append)
    assert any("v1.29.0" in line and "privrepomap setup" in line for line in lines)
    assert not any("not-a-pack" in line for line in lines)

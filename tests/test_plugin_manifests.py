"""Plugin and marketplace manifests stay consistent with the package (no network)."""

from __future__ import annotations

import json
import subprocess
import tomllib
from pathlib import Path

from privrepomap import claude

ROOT = Path(__file__).resolve().parents[1]
PYPROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
VERSION = PYPROJECT["project"]["version"]
CLAUDE_PLUGIN = ROOT / "claude-plugins" / "privrepomap"
CODEX_PLUGIN = ROOT / "plugins" / "reapermap"


def _json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_versions_match_pyproject():
    for manifest in (CLAUDE_PLUGIN / ".claude-plugin" / "plugin.json",
                     CODEX_PLUGIN / "plugin.json",
                     CODEX_PLUGIN / ".codex-plugin" / "plugin.json"):
        assert _json(manifest)["version"] == VERSION, manifest


def test_marketplaces_point_at_existing_plugins():
    market = _json(ROOT / ".claude-plugin" / "marketplace.json")
    names = {p["name"] for p in market["plugins"]}
    assert {"privrepomap", "godot-lsp"} <= names
    for plugin in market["plugins"]:
        src = ROOT / plugin["source"]
        assert (src / ".claude-plugin" / "plugin.json").is_file(), src
        assert _json(src / ".claude-plugin" / "plugin.json")["name"] == plugin["name"]
    assert not (ROOT / "claude-plugins" / ".claude-plugin").exists()  # one marketplace only
    codex = _json(ROOT / ".agents" / "plugins" / "marketplace.json")
    for plugin in codex["plugins"]:
        assert (ROOT / plugin["source"]["path"] / "plugin.json").is_file()


def test_claude_plugin_has_no_bin_and_uses_installed_scripts():
    # claude.ai / Cowork refuse plugins with a top-level bin/; the runtime comes from PATH.
    assert not (CLAUDE_PLUGIN / "bin").exists()
    servers = _json(CLAUDE_PLUGIN / ".mcp.json")["mcpServers"]
    scripts = PYPROJECT["project"]["scripts"]
    for server in servers.values():
        assert server["command"] in scripts
        assert not server.get("args")


def test_no_downloader_in_any_mcp_config():
    # uvx/npx resolve (and may download) at launch, putting network on the query path.
    for path in (CLAUDE_PLUGIN / ".mcp.json", CODEX_PLUGIN / "mcp.json"):
        text = path.read_text(encoding="utf-8")
        for bad in ("uvx", "npx", "http://", "https://", "pipx"):
            assert bad not in text, (path, bad)


def test_claude_plugin_hooks_fail_soft_without_privrepomap(tmp_path):
    hooks = _json(CLAUDE_PLUGIN / "hooks" / "hooks.json")["hooks"]
    commands = [h["command"] for groups in hooks.values() for g in groups for h in g["hooks"]]
    assert len(commands) == 2
    assert any("hook session-start --plugin" in c for c in commands)
    assert any("hook post-edit --plugin" in c for c in commands)
    for cmd in commands:
        res = subprocess.run(["/bin/sh", "-c", cmd], env={"PATH": str(tmp_path)},
                             input="{}", capture_output=True, text=True, timeout=10)
        assert res.returncode == 0 and not res.stdout, (cmd, res)
    assert hooks["PostToolUse"][0]["matcher"] == claude.EDIT_MATCHER


def test_claude_plugin_skill_matches_claude_install():
    skill = CLAUDE_PLUGIN / "skills" / "privrepomap" / "SKILL.md"
    assert skill.read_text(encoding="utf-8") == claude.SKILL_MD

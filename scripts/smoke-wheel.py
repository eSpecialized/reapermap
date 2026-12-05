"""Exercise the installed wheel and Codex launcher from disposable Git checkouts."""

import asyncio
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from privrepomap.scm import get_scm_fname

PROJECT = Path(__file__).resolve().parents[1]
BIN = Path(sys.executable).absolute().parent
LAUNCHER = PROJECT / "plugins/reapermap/bin/reapermap"
FIXTURES = {
    "c": ("shape_area", "shapes.c"),
    "cpp": ("Circle", "shape.hpp"),
    "gdscript": ("Player", "actors/player.gd"),
    "javascript": ("Square", "shapes.js"),
    "python": ("Square", "shapes.py"),
    "swift": ("Drawable", "Shapes.swift"),
}


def run(command, cwd, env=None, *, input=None, check=True):
    return subprocess.run(
        command, cwd=cwd, env=env, input=input, check=check,
        capture_output=True, text=True, timeout=20,
    )


def confirm_definition(payload, symbol, filename, *, mcp=False):
    rows = payload["results"] if mcp else payload
    assert any(
        row["name"] == symbol and row["file"] == filename and (not mcp or row["kind"] == "def")
        for row in rows
    ), payload


async def check_mcp(root, cwd, env, outside=None, *, missing=False, unbound=False):
    program = (
        ["/bin/sh", str(LAUNCHER), "mcp"] if outside else [str(BIN / "privrepomap-mcp")]
    )
    params = StdioServerParameters(command=program[0], args=program[1:], cwd=cwd, env=env)
    async with asyncio.timeout(30), stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            names = {tool.name for tool in (await session.list_tools()).tools}
            assert {"repo_map", "search_identifiers"} <= names, names

            async def call(name, **args):
                result = (await session.call_tool(name, args)).model_dump(by_alias=True)
                assert not result["isError"], result
                if result.get("structuredContent") is not None:
                    return result["structuredContent"]
                return json.loads(result["content"][0]["text"])

            base = {"project_root": str(root), "query": "Square"}
            result = await call("search_identifiers", **base)
            if unbound:
                assert "bin/reapermap bind" in result["error"], result
                return
            if missing:
                assert result["results"] == [], result
                assert any("privrepomap-fetch-grammars python" in w for w in result["warnings"])
                repeated = await call("search_identifiers", **base)
                assert repeated["warnings"] == result["warnings"], repeated
                response = await call("repo_map", project_root=str(root), token_limit=768)
                assert response["warnings"] == result["warnings"], response
                return

            confirm_definition(result, "Square", "shapes.py", mcp=True)
            response = await call("repo_map", project_root=str(root), token_limit=768)
            assert "Square" in response["map"], response
            assert response["report"]["definition_matches"] > 0, response
            if outside:
                denied = await call("search_identifiers", **{**base, "project_root": str(outside)})
                assert "bound Git checkout" in denied["error"], denied
                for path in (str(outside / "outside.py"), "../outside.py", "outside.py"):
                    denied = await call("repo_map", project_root=str(root), other_files=[path])
                    assert "inside the active Git checkout" in denied["error"], denied
                scan = await call("search_identifiers", project_root=str(root), query="Outside")
                assert scan["results"] == [], scan


def main():
    assert not Path.cwd().resolve().is_relative_to(PROJECT), "run outside the source checkout"
    assert "PRIVREPOMAP_QUERIES" not in os.environ
    query = Path(get_scm_fname("python"))
    assert query.parent.name == "tree-sitter-language-pack", query
    assert not query.is_relative_to(PROJECT), query
    assert (query.parent / "README.md").is_file()
    assert (query.parent.parent / "tree-sitter-languages/README.md").is_file()
    assert list(query.parents[3].glob("privrepomap-*.dist-info/licenses/NOTICE"))

    with TemporaryDirectory() as tmp:
        workspace = Path(tmp).resolve()
        for lang, (symbol, filename) in FIXTURES.items():
            repo = workspace / lang
            shutil.copytree(PROJECT / "tests/fixtures/languages" / lang, repo)
            output = run([BIN / "privrepomap", "find", symbol, "--exact", "--json"], repo)
            confirm_definition(json.loads(output.stdout), symbol, filename)
            print(f"{lang}: installed CLI found {symbol} in {filename}")

        root = workspace / "python"
        run(["git", "init", "-q"], root)
        nested = root / "nested"
        nested.mkdir()
        outside = workspace / "outside.py"
        outside.write_text("class Outside: pass\n", encoding="utf-8")
        (root / "outside.py").symlink_to(outside)
        runtime = workspace / "runtime"
        runtime.mkdir()
        (runtime / "bin").symlink_to(BIN, target_is_directory=True)
        (runtime / "lib").symlink_to(BIN.parent / "lib", target_is_directory=True)
        (runtime / "pyvenv.cfg").symlink_to(BIN.parent / "pyvenv.cfg")
        env = {**os.environ, "REAPERMAP_RUNTIME": str(runtime)}
        launcher = ["/bin/sh", LAUNCHER]
        asyncio.run(check_mcp(root, workspace, env))
        asyncio.run(check_mcp(root, workspace, env, outside=workspace, unbound=True))
        run([*launcher, "bind"], nested, env)
        asyncio.run(check_mcp(root, workspace, env, outside=workspace))
        print("Standalone and checkout-scoped MCP passed positive, unbound and scope checks")

        hook_input = json.dumps({"cwd": str(nested), "source": "startup"})
        hook = run([*launcher, "session-start"], PROJECT, env, input=hook_input)
        context = json.loads(hook.stdout)["hookSpecificOutput"]
        assert context["hookEventName"] == "SessionStart"
        assert "Square" in context["additionalContext"] and "Outside" not in context["additionalContext"]

        # The hook reads an existing index only: an unindexed checkout gets no map (no scan),
        # and a checkout that is not the bound one gets nothing.
        unindexed = workspace / "unindexed-checkout"
        unindexed.mkdir()
        run(["git", "init", "-q"], unindexed)
        (unindexed / "source.py").write_text("def symbol(): pass\n", encoding="utf-8")
        run([*launcher, "bind"], unindexed, env)
        previous = run([*launcher, "session-start"], PROJECT, env, input=hook_input)
        assert not previous.stdout and not previous.stderr, previous
        fresh = run([*launcher, "session-start"], PROJECT, env,
                    input=json.dumps({"cwd": str(unindexed), "source": "startup"}))
        assert not fresh.stdout and not fresh.stderr, fresh
        assert not (unindexed / ".privrepomap").exists()

        malformed = run([*launcher, "session-start"], PROJECT, env, input="{")
        assert not malformed.stdout and "skipped" in malformed.stderr
        absent = {**env, "REAPERMAP_RUNTIME": str(workspace / "missing-runtime")}
        server = run([*launcher, "mcp"], nested, absent, check=False)
        hook = run([*launcher, "session-start"], nested, absent, input=hook_input)
        assert server.returncode != 0 and not server.stdout and "bin/setup" in server.stderr
        assert not hook.stdout and "bin/setup" in hook.stderr
        print("SessionStart scope, no-scan startup, hook failure and missing runtime passed")

        missing_env = {**env, "TREE_SITTER_LANGUAGE_PACK_CACHE_DIR": str(workspace / "empty-cache")}
        missing = workspace / "missing-grammar"
        missing.mkdir()
        shutil.copyfile(root / "shapes.py", missing / "shapes.py")
        run(["git", "init", "-q"], missing)
        empty = run([BIN / "privrepomap", "find", "Square", "--exact", "--json"], missing, missing_env)
        assert json.loads(empty.stdout) == []
        assert "privrepomap-fetch-grammars python" in empty.stderr, empty.stderr
        run([*launcher, "bind"], missing, missing_env)
        asyncio.run(check_mcp(missing, workspace, missing_env, outside=workspace, missing=True))
        print("Missing grammar reported a setup command in the installed CLI and MCP")


if __name__ == "__main__":
    main()

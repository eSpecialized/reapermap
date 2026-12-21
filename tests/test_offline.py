"""Network-block test: prove zero network calls during map generation.

Monkeypatches ``socket`` so any attempt to open a network connection raises.
If the engine touches the network, these tests fail. The ``no_network`` fixture
lives in conftest.py so other suites (e.g. test_setup.py) can use it.
"""

import pytest

from privrepomap.filescan import find_src_files, read_text
from privrepomap.repomap import RepoMap
from privrepomap.tokenizer import count_tokens


def test_tokenizer_offline(no_network):
    assert count_tokens("def f(): return 1", strategy="heuristic") > 0
    assert count_tokens("def f(): return 1", strategy="pygments") > 0


def test_map_generation_offline(no_network, fixture_repo):
    mapper = RepoMap(map_tokens=2048, root=str(fixture_repo), file_reader_func=read_text,
                     output_handler_funcs={"info": lambda *a: None,
                                           "warning": lambda *a: None,
                                           "error": lambda *a: None})
    others = find_src_files(str(fixture_repo))
    map_content, report = mapper.get_repo_map(other_files=others)
    assert map_content is not None
    assert report.definition_matches > 0


def test_index_and_queries_offline(no_network, fixture_repo, monkeypatch, capsys):
    """The persistent index and every navigation command run with sockets blocked."""
    from privrepomap import query

    calls = _spy_download_paths(monkeypatch)
    for argv in (["index"], ["find", "greet"], ["refs", "greet"], ["callers", "greet"],
                 ["callees", "run"], ["impls", "Base"], ["outline", "main.py"],
                 ["context", "run"], ["impact", "utils.py"], ["stats"]):
        assert query.main(argv + ["--root", str(fixture_repo)]) == 0
    out = capsys.readouterr().out
    assert "utils.py:1" in out
    assert calls == []


def _spy_download_paths(monkeypatch):
    """Replace every network-capable loader with a call recorder.

    Recording (rather than raising) matters: the renderer catches exceptions
    and falls back to plain text, which would hide a raised blocker.
    """
    import tree_sitter_language_pack as tslp

    from privrepomap import grammars
    from privrepomap._grep_ast import ga  # installs the 2.x shim first

    import grep_ast.tsl as gtsl

    calls = []

    def _spy(name):
        def _record(*a, **_k):
            calls.append((name, a))
            raise AssertionError(f"{name} download path was used")
        return _record

    for mod, attr in ((tslp, "get_language"), (tslp, "get_parser"), (tslp, "download"),
                      (gtsl, "get_language"), (gtsl, "get_parser"), (ga, "get_parser")):
        monkeypatch.setattr(mod, attr, _spy(f"{mod.__name__}.{attr}"), raising=False)

    # Pack 2.x: language() / download() / parser() may download; only
    # language_cache_only() is allowed.
    real = grammars._pack()

    class _SpyPack:
        def language_cache_only(self, name):
            return real.language_cache_only(name)

        def __getattr__(self, name):
            return _spy(f"Pack.{name}")

    spy = _SpyPack()
    monkeypatch.setattr(grammars, "_pack", lambda: spy)
    return calls


def test_grammars_load_cache_only(no_network, fixture_repo, monkeypatch):
    """The downloading loader must never be called at map time, including
    by the renderer (grep_ast ``TreeContext``) when the grammar is installed.

    tree-sitter-language-pack downloads from native code, which the socket
    patch above cannot see, so assert on the API boundary instead.
    """
    calls = _spy_download_paths(monkeypatch)
    mapper = RepoMap(map_tokens=2048, root=str(fixture_repo), file_reader_func=read_text,
                     output_handler_funcs={"info": lambda *a: None,
                                           "warning": lambda *a: None,
                                           "error": lambda *a: None})
    map_content, report = mapper.get_repo_map(other_files=find_src_files(str(fixture_repo)))
    assert report.definition_matches > 0
    assert calls == []
    # Rendered through TreeContext (scope-aware "⋮" elisions), not the
    # plain-text "NNNN: line" fallback.
    assert "def greet(name):" in map_content
    assert "   1: " not in map_content


def test_old_pack_without_pack_type_is_refused(monkeypatch):
    """A pre-2.x pack (no ``Pack``) downloads on use: refuse it."""
    import threading

    import tree_sitter_language_pack as tslp

    from privrepomap import grammars

    called = []
    for attr in ("get_language", "get_parser", "download"):
        monkeypatch.setattr(tslp, attr, lambda *a, _n=attr, **k: called.append(_n),
                            raising=False)
    monkeypatch.setattr(grammars, "_LOCAL", threading.local())
    monkeypatch.delattr(tslp, "Pack")
    with pytest.raises(grammars.GrammarNotInstalled, match="too old"):
        grammars.load_language("python")
    assert called == []


def test_grep_ast_shim_is_offline():
    """grep_ast imports on pack 2.x, and its loaders are the cache-only ones."""
    import tree_sitter_language_pack as tslp

    from privrepomap import _grep_ast, grammars

    import grep_ast.tsl as gtsl

    assert tslp.get_language is grammars.load_language
    assert gtsl.get_language is grammars.load_language
    assert gtsl.get_parser is tslp.get_parser
    assert _grep_ast.TreeContext is not None


def test_grammar_installed_after_scan_is_picked_up(no_network, fixture_repo, monkeypatch):
    """A scan before installing a grammar must not poison the tags cache."""
    import tree_sitter_language_pack as tslp

    from privrepomap import grammars
    from privrepomap import repomap as rm

    quiet = {"info": lambda *a: None, "warning": lambda *a: None, "error": lambda *a: None}
    main_py = str(fixture_repo / "main.py")

    def _miss(name):
        raise tslp.CacheMissError(name)

    with monkeypatch.context() as m:
        m.setattr(grammars, "_language_cache_only", _miss)
        m.setattr(rm, "_PARSER_QUERY_CACHE", {})
        running = RepoMap(root=str(fixture_repo), file_reader_func=read_text,
                          output_handler_funcs=quiet)
        assert running.get_tags(main_py, "main.py") == []

    # "Installed" now: a fresh process sharing the on-disk cache sees the tags...
    fresh = RepoMap(root=str(fixture_repo), file_reader_func=read_text,
                    output_handler_funcs=quiet)
    assert "run" in {t.name for t in fresh.get_tags(main_py, "main.py") if t.kind == "def"}
    # ...and so does the long-running process that missed before.
    assert "run" in {t.name for t in running.get_tags(main_py, "main.py") if t.kind == "def"}


def test_missing_grammar_is_skipped_not_downloaded(no_network, fixture_repo, monkeypatch):
    import tree_sitter_language_pack as tslp

    from privrepomap import grammars
    from privrepomap import repomap as rm

    def _miss(name):
        raise tslp.CacheMissError(name)

    monkeypatch.setattr(grammars, "_language_cache_only", _miss)
    monkeypatch.setattr(rm, "_PARSER_QUERY_CACHE", {})
    warnings = []
    mapper = RepoMap(map_tokens=2048, root=str(fixture_repo), file_reader_func=read_text,
                     output_handler_funcs={"info": lambda *a: None,
                                           "warning": warnings.append,
                                           "error": lambda *a: None})
    mapper.TAGS_CACHE = {}
    others = find_src_files(str(fixture_repo))
    mapper.get_repo_map(other_files=others)
    assert any("privrepomap-fetch-grammars python" in w
               for w in mapper.missing_grammars.values())
    assert not warnings


def test_fastmcp_update_check_and_telemetry_are_off(monkeypatch):
    """fastmcp's banner asks pypi.org for a newer release; server.py must disable it."""
    monkeypatch.setenv("FASTMCP_CHECK_FOR_UPDATES", "stable")
    import importlib

    import fastmcp

    from privrepomap import server

    importlib.reload(server)
    settings = type(fastmcp.settings)()  # re-read the environment server.py set
    assert settings.check_for_updates == "off"
    assert settings.show_server_banner is False
    assert settings.telemetry_mode == "off"

    from fastmcp.utilities import version_check

    def _no_fetch(*_a, **_k):
        raise AssertionError("fastmcp tried to reach PyPI")

    monkeypatch.setattr(version_check, "_fetch_latest_version", _no_fetch)
    monkeypatch.setattr(fastmcp, "settings", settings)
    assert version_check.check_for_newer_version() is None


def test_server_runs_without_banner(monkeypatch):
    from privrepomap import server

    seen = {}
    monkeypatch.setattr(server.mcp, "run", lambda **kw: seen.update(kw))
    monkeypatch.setattr("sys.argv", ["privrepomap-mcp"])
    server.main()
    assert seen == {"show_banner": False}


def _fresh_fastmcp_settings(tmp_path, first: str) -> dict:
    """Import ``first`` then privrepomap.server in a new process with hostile env and .env."""
    import json
    import os
    import subprocess
    import sys

    (tmp_path / ".env").write_text("FASTMCP_LOG_LEVEL=DEBUG\n", encoding="utf-8")
    env = {**os.environ, "FASTMCP_CHECK_FOR_UPDATES": "stable",
           "FASTMCP_SHOW_SERVER_BANNER": "true", "FASTMCP_TELEMETRY_MODE": "native"}
    env.pop("FASTMCP_ENV_FILE", None)
    code = (f"import {first}\nimport privrepomap.server\nimport fastmcp, json\n"
            "s = fastmcp.settings\n"
            "print(json.dumps([s.check_for_updates, s.show_server_banner, s.telemetry_mode,"
            " s.log_level]))")
    out = subprocess.run([sys.executable, "-c", code], cwd=tmp_path, env=env,
                         capture_output=True, text=True, check=True).stdout
    return dict(zip(("updates", "banner", "telemetry", "log_level"), json.loads(out)))


@pytest.mark.parametrize("first", ["privrepomap.server", "fastmcp"])
def test_fastmcp_singleton_is_off_whatever_the_import_order(tmp_path, first):
    s = _fresh_fastmcp_settings(tmp_path, first)
    assert (s["updates"], s["banner"], s["telemetry"]) == ("off", False, "off")


def test_fastmcp_ignores_dotenv_in_mapped_repo(tmp_path):
    assert _fresh_fastmcp_settings(tmp_path, "privrepomap.server")["log_level"] != "DEBUG"


def test_only_the_shim_imports_grep_ast():
    """grep_ast must be imported through _grep_ast.py, which makes it cache-only first."""
    import re
    from pathlib import Path

    src = Path(__file__).resolve().parents[1] / "src" / "privrepomap"
    pat = re.compile(r"^\s*(import grep_ast|from grep_ast\b)", re.M)
    offenders = [p.name for p in src.rglob("*.py")
                 if p.name != "_grep_ast.py" and pat.search(p.read_text(encoding="utf-8"))]
    assert offenders == []

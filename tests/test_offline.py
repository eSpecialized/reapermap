"""Network-block test: prove zero network calls during map generation.

Monkeypatches ``socket`` so any attempt to open a network connection raises.
If the engine touches the network, these tests fail.
"""

import socket

import pytest

from privrepomap.filescan import find_src_files, read_text
from privrepomap.repomap import RepoMap
from privrepomap.tokenizer import count_tokens


class _BlockedSocket(socket.socket):
    def __init__(self, *args, **kwargs):
        raise OSError("Network access is blocked in offline tests")


@pytest.fixture()
def no_network(monkeypatch):
    def _blocked_connect(*args, **kwargs):
        raise OSError("Network access is blocked in offline tests")

    monkeypatch.setattr(socket, "socket", _BlockedSocket)
    monkeypatch.setattr(socket, "create_connection", _blocked_connect)
    monkeypatch.setattr(socket.socket, "connect", _blocked_connect, raising=False)
    yield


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


def test_grammars_load_cache_only(no_network, fixture_repo, monkeypatch):
    """The downloading loader must never be called at map time.

    tree-sitter-language-pack downloads from native code, which the socket
    patch above cannot see, so assert on the API boundary instead.
    """
    import tree_sitter_language_pack as tslp

    def _no_download(*_a, **_k):
        raise AssertionError("tree_sitter_language_pack download path was used")

    monkeypatch.setattr(tslp, "get_language", _no_download)
    monkeypatch.setattr(tslp, "get_parser", _no_download)
    monkeypatch.setattr(tslp, "download", _no_download, raising=False)
    import grep_ast.grep_ast as ga
    import grep_ast.tsl as gtsl
    monkeypatch.setattr(gtsl, "get_language", _no_download)
    monkeypatch.setattr(gtsl, "get_parser", _no_download)
    monkeypatch.setattr(ga, "get_parser", _no_download)

    test_map_generation_offline(None, fixture_repo)


def test_missing_grammar_is_skipped_not_downloaded(no_network, fixture_repo, monkeypatch):
    import tree_sitter_language_pack as tslp

    from privrepomap import repomap as rm

    def _miss(name):
        raise tslp.CacheMissError(name)

    monkeypatch.setattr(tslp, "get_language_cache_only", _miss)
    monkeypatch.setattr(rm, "_PARSER_QUERY_CACHE", {})
    monkeypatch.setattr(rm, "_MISSING_GRAMMARS", set())
    warnings = []
    mapper = RepoMap(map_tokens=2048, root=str(fixture_repo), file_reader_func=read_text,
                     output_handler_funcs={"info": lambda *a: None,
                                           "warning": warnings.append,
                                           "error": lambda *a: None})
    mapper.TAGS_CACHE = {}
    others = find_src_files(str(fixture_repo))
    mapper.get_repo_map(other_files=others)
    assert any("privrepomap-fetch-grammars python" in w for w in warnings)
    assert len([w for w in warnings if "not installed" in w]) == 1  # warned once

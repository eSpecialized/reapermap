#!/usr/bin/env python3
"""FastMCP server exposing privrepomap as offline MCP tools.

Tools:
  * ``repo_map`` — generate a token-bounded structural repository map.
  * ``search_identifiers`` — search code definitions/references by name.

Privacy: stateless stdio transport, telemetry disabled, all output redacted.
No network calls are made.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

# Disable FastMCP / framework telemetry before importing it. These are forced,
# not defaults: a user environment must not be able to turn the network back on.
# FASTMCP_CHECK_FOR_UPDATES: fastmcp's startup banner otherwise asks pypi.org for
# a newer fastmcp every 12 hours. FASTMCP_TELEMETRY_MODE: no OpenTelemetry spans.
os.environ["FASTMCP_CHECK_FOR_UPDATES"] = "off"
os.environ["FASTMCP_SHOW_SERVER_BANNER"] = "false"
os.environ["FASTMCP_TELEMETRY_MODE"] = "off"
os.environ["FASTMCP_DISABLE_TELEMETRY"] = "1"
os.environ["DO_NOT_TRACK"] = "1"
os.environ["ANONYMIZED_TELEMETRY"] = "False"
# fastmcp reads a .env from the cwd, which may be the repo being mapped.
os.environ["FASTMCP_ENV_FILE"] = os.devnull

from fastmcp import FastMCP, settings

from .codex import read_bound_checkout
from .filescan import find_checkout, find_src_files, is_test_path, read_text
from .langs import LINK_PREFIXES, is_link_name
from .redact import redact
from .repomap import RepoMap
from .tokenizer import count_tokens

# A host may have imported fastmcp before this module, so its settings object
# already read the environment: switch the live object off too. fastmcp reads
# these at call time.
settings.check_for_updates = "off"
settings.show_server_banner = False
settings.telemetry_mode = "off"

# Multiplier applied to a match's rank when it lives in a test file, so that
# canonical (non-test) definitions win for architectural identifier searches.
TEST_PATH_RANK_PENALTY = 0.1

# Logging: errors only, to stderr (stdout is the MCP channel).
logging.basicConfig(level=logging.ERROR, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("privrepomap.server")
logging.getLogger("fastmcp").setLevel(logging.ERROR)

settings.stateless_http = True

mcp = FastMCP("PrivRepoMapServer")
_checkout_file: Optional[Path] = None


def _token_counter(text: str) -> int:
    return count_tokens(text, strategy="heuristic")


def _request_root(project_root: str, *file_lists: Optional[List[str]]) -> Path:
    root = Path(project_root).resolve()
    if _checkout_file is not None:
        boundary = read_bound_checkout(_checkout_file)
        if boundary is None:
            raise ValueError("Run the plugin's bin/reapermap bind from the active Git checkout.")
        if root != boundary or find_checkout(str(root)) != boundary:
            raise ValueError(f"Use the bound Git checkout as project_root: {boundary}. "
                             "To switch, run the plugin's bin/reapermap bind from your checkout.")
        for files in file_lists:
            for filename in files or ():
                if not (root / filename).resolve().is_relative_to(root):
                    raise ValueError("Requested files must be inside the active Git checkout.")
    if not root.is_dir():
        raise ValueError(f"Project root directory not found: {project_root}")
    return root


@mcp.tool()
async def repo_map(
    project_root: str,
    chat_files: Optional[List[str]] = None,
    other_files: Optional[List[str]] = None,
    token_limit: Any = 8192,
    exclude_unranked: bool = False,
    force_refresh: bool = False,
    mentioned_files: Optional[List[str]] = None,
    mentioned_idents: Optional[List[str]] = None,
    verbose: bool = False,
    max_context_window: Optional[int] = None,
    include_globs: Optional[List[str]] = None,
    exclude_globs: Optional[List[str]] = None,
    source_only: bool = False,
) -> Dict[str, Any]:
    """Generate a structural repository map (offline, secret-redacted).

    Provide filenames relative to ``project_root``. Files passed in
    ``chat_files`` get the highest ranking boost, ``mentioned_files`` a
    mid-level boost, and ``other_files`` a lower one. When ``other_files`` is
    omitted the project root is scanned (respecting ``.gitignore`` and
    skipping secrets). In the Codex plugin the root must be the active Git
    checkout. In standalone mode the caller chooses the local root.

    :param project_root: Absolute path to the project root.
    :param chat_files: Files in active context (highest boost).
    :param other_files: Other relevant files (lower boost).
    :param token_limit: Max tokens for the map (default 8192).
    :param exclude_unranked: Drop PageRank-0 files when True.
    :param force_refresh: Bypass the in-memory map cache.
    :param mentioned_files: Files mentioned in conversation (mid boost).
    :param mentioned_idents: Identifiers mentioned in conversation (boosted).
    :param verbose: Verbose logging.
    :param max_context_window: Used to scale the budget when no chat files.
    :param include_globs: Only scan files matching these globs (when scanning).
    :param exclude_globs: Skip files matching these globs (when scanning).
    :param source_only: Skip test files/directories (when scanning).
    :returns: ``{"map": str, "report": {...}}`` or ``{"error": str}``.
    """
    try:
        root_path = _request_root(project_root, chat_files, other_files, mentioned_files)
    except (ValueError, OSError, RuntimeError) as exc:
        return {"error": str(exc)}

    try:
        token_limit_int = int(token_limit) if token_limit else 8192
    except (TypeError, ValueError):
        token_limit_int = 8192
    if token_limit_int <= 0:
        token_limit_int = 8192

    chat_files_list = chat_files or []
    mentioned_fnames_set = set(mentioned_files) if mentioned_files else None
    mentioned_idents_set = set(mentioned_idents) if mentioned_idents else None

    if other_files:
        effective_other = [str(root_path / f) for f in other_files]
    else:
        effective_other = find_src_files(
            str(root_path),
            include_globs=include_globs,
            exclude_globs=exclude_globs,
            source_only=source_only,
        )

    abs_chat_files = [str(root_path / f) for f in chat_files_list]
    chat_set = set(abs_chat_files)
    abs_other_files = [f for f in effective_other if f not in chat_set]

    if not abs_chat_files and not abs_other_files:
        return {"map": "No files found to generate a map."}

    try:
        repo_mapper = RepoMap(
            map_tokens=token_limit_int,
            root=str(root_path),
            token_counter_func=_token_counter,
            file_reader_func=read_text,
            output_handler_funcs={"info": log.info, "warning": log.warning, "error": log.error},
            verbose=verbose,
            exclude_unranked=exclude_unranked,
            max_context_window=max_context_window,
            checkout_only=_checkout_file is not None,
        )
    except Exception as exc:
        log.exception("Failed to initialize RepoMap")
        return {"error": f"Failed to initialize RepoMap: {exc}"}

    try:
        map_content, file_report = await asyncio.to_thread(
            repo_mapper.get_repo_map,
            chat_files=abs_chat_files,
            other_files=abs_other_files,
            mentioned_fnames=mentioned_fnames_set,
            mentioned_idents=mentioned_idents_set,
            force_refresh=force_refresh,
        )
    except Exception as exc:
        log.exception("Error generating repository map")
        return {"error": f"Error generating repository map: {exc}"}

    report_dict = {
        "excluded": file_report.excluded,
        "definition_matches": file_report.definition_matches,
        "reference_matches": file_report.reference_matches,
        "references_extracted": file_report.references_extracted,
        "total_files_considered": file_report.total_files_considered,
    }
    result = {
        "map": map_content or "No repository map could be generated.",
        "report": report_dict,
    }
    if repo_mapper.missing_grammars:
        result["warnings"] = list(repo_mapper.missing_grammars.values())
    return result


@mcp.tool()
async def search_identifiers(
    project_root: str,
    query: str,
    max_results: int = 50,
    context_lines: int = 2,
    include_definitions: bool = True,
    include_references: bool = True,
    # New optional context params (mirrors repo_map) so ranking + boosts can be applied.
    chat_files: Optional[List[str]] = None,
    other_files: Optional[List[str]] = None,
    mentioned_files: Optional[List[str]] = None,
    mentioned_idents: Optional[List[str]] = None,
    force_refresh: bool = False,
    source_only: bool = False,
) -> Dict[str, Any]:
    """Search code identifiers by name (offline, secret-redacted).

    Use a bare identifier name (no prefixes/suffixes). The match is
    case-insensitive. When chat_files / mentioned_* are supplied the results
    are ranked using the same PageRank + boost machinery as repo_map, so
    primary architectural definitions surface first. Exact-name matches and
    non-test files are preferred, so canonical definitions outrank test classes.

    :param project_root: Absolute path to the project root (the active checkout in Codex).
    :param query: Identifier name to search for.
    :param max_results: Maximum number of matches to return.
    :param context_lines: Lines of context around each match.
    :param include_definitions: Include definition matches.
    :param include_references: Include reference matches.
    :param chat_files: Files in active context (highest boost for ranking).
    :param other_files: Explicit file list to restrict the search scope.
    :param mentioned_files: Mentioned files (mid boost).
    :param mentioned_idents: Mentioned identifiers (strong boost for exact name matches).
    :param force_refresh: Bypass in-memory caches (tags are still mtime-based).
    :param source_only: Restrict the scan to non-test files.
    :returns: ``{"results": [...], "report": {...}}`` or ``{"error": str}``.
    """
    try:
        return await asyncio.to_thread(
            _run_search_identifiers,
            project_root=project_root,
            query=query,
            max_results=max_results,
            context_lines=context_lines,
            include_definitions=include_definitions,
            include_references=include_references,
            chat_files=chat_files,
            other_files=other_files,
            mentioned_files=mentioned_files,
            mentioned_idents=mentioned_idents,
            force_refresh=force_refresh,
            source_only=source_only,
        )
    except Exception as exc:
        log.exception("Error searching identifiers")
        return {"error": f"Error searching identifiers: {exc}"}


def _run_search_identifiers(
    project_root: str,
    query: str,
    max_results: int = 50,
    context_lines: int = 2,
    include_definitions: bool = True,
    include_references: bool = True,
    chat_files: Optional[List[str]] = None,
    other_files: Optional[List[str]] = None,
    mentioned_files: Optional[List[str]] = None,
    mentioned_idents: Optional[List[str]] = None,
    force_refresh: bool = False,
    source_only: bool = False,
) -> Dict[str, Any]:
    """Synchronous implementation for search_identifiers."""
    try:
        root_path = _request_root(project_root, chat_files, other_files, mentioned_files)
    except (ValueError, OSError, RuntimeError) as exc:
        return {"error": str(exc)}

    repo_mapper = RepoMap(
        root=str(root_path),
        token_counter_func=_token_counter,
        file_reader_func=read_text,
        output_handler_funcs={"info": log.info, "warning": log.warning, "error": log.error},
        verbose=False,
        # Keep all matching definitions for recall: with working PageRank an
        # unreferenced definition can fall below the unranked threshold, so we
        # rely on the result ordering (exact-match + test penalty) instead of
        # dropping low-rank files outright.
        exclude_unranked=False,
        checkout_only=_checkout_file is not None,
    )

    # Determine effective file scope (same logic as repo_map).
    chat_list = chat_files or []
    abs_chat_files = [str(root_path / f) for f in chat_list]
    chat_set = set(abs_chat_files)

    if other_files:
        effective_other = [str(root_path / f) for f in other_files]
    else:
        effective_other = find_src_files(str(root_path), source_only=source_only)

    abs_other_files = [f for f in effective_other if f not in chat_set]

    mentioned_fnames_set = set(mentioned_files) if mentioned_files else None
    mentioned_idents_set = set(mentioned_idents) if mentioned_idents else None

    # Go through the ranked path (the key fix for the review complaint).
    # This gives us PageRank + chat/mentioned boosts for free.
    ranked_defs, file_report = repo_mapper.get_ranked_tags(
        abs_chat_files, abs_other_files, mentioned_fnames_set, mentioned_idents_set
    )

    # Build a quick lookup of the best rank per file (post-boost).
    file_rank: Dict[str, float] = {}
    for score, tag in ranked_defs:
        rel = tag.rel_fname
        if rel not in file_rank or score > file_rank[rel]:
            file_rank[rel] = score

    query_lower = query.lower()
    # Godot ``res://`` path tags are graph plumbing; only surface them
    # (defs and refs alike) when the caller is actually searching for a path.
    path_query = query.startswith(LINK_PREFIXES)

    # Matching defs come from the already-ranked list (best first).
    scored: List[tuple] = []
    if include_definitions:
        for score, tag in ranked_defs:
            if is_link_name(tag.name) and not path_query:
                continue
            if query_lower in tag.name.lower():
                scored.append((score, tag, "def"))

    # Refs (if requested) require a second pass over the effective files;
    # they get the file's rank (no per-ref boost) so architectural context still wins.
    if include_references:
        all_files_for_refs = abs_chat_files + abs_other_files
        for fp in all_files_for_refs:
            try:
                rel = str(Path(fp).relative_to(root_path))
            except ValueError:
                rel = fp
            for tag in repo_mapper.get_tags(fp, rel):
                if tag.kind != "ref" or (is_link_name(tag.name) and not path_query):
                    continue
                if query_lower in tag.name.lower():
                    fr = file_rank.get(tag.rel_fname, 0.0)
                    scored.append((fr, tag, "ref"))

    # Final ordering balances three signals:
    #   1. Exact identifier match (canonical definition) outranks substring hits,
    #      so e.g. `ThreeMatch` beats `ThreeMatchTests` for the query "ThreeMatch".
    #   2. PageRank/boost score, penalized for test files so non-test definitions
    #      surface first on architectural queries.
    #   3. Definitions before references, then match position and line.
    def _sort_key(item: tuple) -> tuple:
        raw_score, tag, kind = item
        is_test = is_test_path(tag.rel_fname)
        adjusted = raw_score * (TEST_PATH_RANK_PENALTY if is_test else 1.0)
        if tag.name == query:
            exact = 0  # case-sensitive exact (``Rpg`` beats ``RPG``)
        elif tag.name.lower() == query_lower:
            exact = 1
        else:
            exact = 2
        return (
            exact,
            # An exact definition must not drown under its own references:
            # a heavily used class (``Rpg``) has hundreds of refs living in
            # higher-ranked files than the one file that defines it.
            0 if (kind == "def" and exact < 2) else 1,
            -adjusted,
            0 if kind == "def" else 1,
            tag.name.lower().find(query_lower),
            tag.line,
        )

    scored.sort(key=_sort_key)
    # One hit per (file, line, name, kind): `Honour.f(x, Honour.Y)` is one
    # place to look, and duplicates would eat the max_results budget.
    seen: set = set()
    unique: List[tuple] = []
    for item in scored:
        key = (item[1].rel_fname, item[1].line, item[1].name, item[2])
        if key not in seen:
            seen.add(key)
            unique.append(item)
    scored = unique[:max_results]

    results = []
    for score, tag, kind in scored:
        abs_f = str(root_path / tag.rel_fname)
        start_line = max(1, tag.line - context_lines)
        end_line = tag.line + context_lines
        context = repo_mapper.render_tree(abs_f, tag.rel_fname, list(range(start_line, end_line + 1)))
        if context:
            results.append(
                {
                    "file": tag.rel_fname,
                    "line": tag.line,
                    "name": tag.name,
                    "kind": kind,
                    "context": redact(context),
                    "rank": round(score, 4),
                }
            )

    report = {
        "total_files_considered": file_report.total_files_considered,
        "definition_matches": file_report.definition_matches,
        "reference_matches": file_report.reference_matches,
        "references_extracted": file_report.references_extracted,
    }
    result = {"results": results, "report": report}
    if repo_mapper.missing_grammars:
        result["warnings"] = list(repo_mapper.missing_grammars.values())
    return result


def main() -> None:
    """Run the MCP server over stdio."""
    global _checkout_file
    parser = argparse.ArgumentParser(prog="privrepomap-mcp")
    parser.add_argument("--checkout-file", type=Path,
                        help="restrict requests to the Git checkout bound by the plugin user")
    args = parser.parse_args()
    _checkout_file = args.checkout_file
    mcp.run(show_banner=False)  # the banner is what runs fastmcp's PyPI update check


if __name__ == "__main__":
    main()

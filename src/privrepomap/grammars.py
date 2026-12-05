"""Offline tree-sitter grammar loading, plus the one explicit fetch step.

``tree-sitter-language-pack`` 1.x does not ship compiled grammars in the
wheel: its ``get_language()`` downloads a grammar the first time it is used,
from native code that bypasses Python's ``socket`` module. That would break
privrepomap's zero-network invariant at map time.

So map-time loading here is **cache-only**: a grammar that is not already on
disk is reported as missing and the file is skipped. Grammars are installed
once, deliberately, with ``privrepomap-fetch-grammars`` (the only command in
this package that touches the network; ``privrepomap setup`` calls the same
fetch).
"""

from __future__ import annotations

import argparse
import sys
from typing import Any, Iterable, List, Optional

from .scm import SCM_FILES


class GrammarNotInstalled(RuntimeError):
    """Raised when a grammar is not in the local cache (we never download)."""


def missing_grammar_message(lang: str) -> str:
    return (f"tree-sitter grammar '{lang}' is not installed locally; "
            f"run `privrepomap-fetch-grammars {lang}` once (needs network)")


def _pack():
    try:
        import tree_sitter_language_pack as tslp
    except ImportError:
        return None
    return tslp


def load_language(lang: str) -> Any:
    """Return the tree-sitter ``Language`` for ``lang`` without network access.

    Uses ``get_language_cache_only`` when the language pack provides it.
    Pre-1.0 packs (and ``tree_sitter_languages``) bundle their grammars in
    the wheel, so their plain ``get_language`` is already offline. A 1.x pack
    without the cache-only API (< 1.29) downloads on first use, so it is
    refused rather than called.
    """
    tslp = _pack()
    cache_only = getattr(tslp, "get_language_cache_only", None) if tslp else None
    if cache_only is None:
        if tslp is not None and _pack_major_version() >= 1:
            raise GrammarNotInstalled(
                "tree-sitter-language-pack is too old to load grammars offline; "
                "upgrade to >= 1.29.0"
            )
        from grep_ast.tsl import get_language

        return get_language(lang)
    try:
        return cache_only(lang)
    except Exception as err:
        raise GrammarNotInstalled(missing_grammar_message(lang)) from err


def _pack_major_version() -> int:
    try:
        from importlib.metadata import version

        return int(version("tree-sitter-language-pack").split(".", 1)[0])
    except Exception:
        # Unknown version: assume the downloading 1.x behaviour (fail closed).
        return 1


def installed_languages() -> List[str]:
    tslp = _pack()
    fn = getattr(tslp, "downloaded_languages", None) if tslp else None
    return sorted(fn()) if fn else []


def _default_languages() -> List[str]:
    """Languages privrepomap ships a tags query for and the pack knows."""
    tslp = _pack()
    known = set(tslp.manifest_languages()) if tslp and hasattr(tslp, "manifest_languages") else set()
    return sorted(lang for lang in SCM_FILES if not known or lang in known)


def fetch(languages: Iterable[str]) -> int:
    """Download grammars into the language-pack cache. Network access!"""
    tslp = _pack()
    if tslp is None or not hasattr(tslp, "download"):
        print("This tree-sitter pack bundles its grammars; nothing to fetch.")
        return 0
    langs = sorted(set(languages))
    tslp.download(langs)
    return len(langs)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="privrepomap-fetch-grammars",
        description=(
            "Download tree-sitter grammars once so privrepomap can run offline. "
            "This is the ONLY privrepomap command that uses the network."
        ),
    )
    parser.add_argument(
        "languages", nargs="*",
        help="grammar names (e.g. gdscript python swift). Default: every language "
             "privrepomap has a tags query for.",
    )
    parser.add_argument("--list", action="store_true", help="list installed grammars and exit")
    args = parser.parse_args(argv)

    if args.list:
        print("\n".join(installed_languages()) or "(none installed)")
        return 0

    langs = args.languages or _default_languages()
    try:
        count = fetch(langs)
    except Exception as err:
        print(f"fetch failed: {err}", file=sys.stderr)
        return 1
    print(f"Installed {count} grammar(s): {', '.join(sorted(langs))}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())

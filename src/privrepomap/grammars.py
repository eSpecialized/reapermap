"""Offline tree-sitter grammar loading, plus the one explicit fetch step.

``tree-sitter-language-pack`` 2.x does not ship compiled grammars in the
wheel: its top-level ``get_language()`` and ``Pack.language()`` download a
grammar the first time it is used, from native code that bypasses Python's
``socket`` module. That would break privrepomap's zero-network invariant at
map time.

So map-time loading here is **cache-only** (``Pack.language_cache_only``,
which raises ``CacheMissError`` instead of downloading): a grammar that is not
already on disk is reported as missing and the file is skipped. Grammars are
installed once, deliberately, with ``privrepomap-fetch-grammars`` (the only
command in this package that touches the network; ``privrepomap setup`` calls
the same fetch). Packs older than 2.x (no ``Pack`` type) are refused.
"""

from __future__ import annotations

import argparse
import sys
import threading
from typing import Any, Iterable, List, Optional

from .scm import SCM_FILES


class GrammarNotInstalled(RuntimeError):
    """Raised when a grammar is not in the local cache (we never download)."""


def missing_grammar_message(lang: str) -> str:
    return (f"tree-sitter grammar '{lang}' is not installed locally; "
            f"run `privrepomap-fetch-grammars {lang}` once (needs network)")


TOO_OLD = ("tree-sitter-language-pack is too old to load grammars offline; "
           "upgrade to >= 2.2 (`uv tool upgrade privrepomap`)")

# Pack 2.x is a pyo3 "unsendable" object: using one from a thread other than
# the one that made it panics. MCP tools run RepoMap work in worker threads,
# so keep one Pack per thread.
_LOCAL = threading.local()


def _pack():
    """This thread's default language-pack ``Pack`` (2.x), or None if unavailable."""
    pack = getattr(_LOCAL, "pack", None)
    if pack is None:
        try:
            import tree_sitter_language_pack as tslp
        except ImportError:
            return None
        cls = getattr(tslp, "Pack", None)
        if cls is None:
            return None
        pack = _LOCAL.pack = cls.default()
    return pack


def _language_cache_only(lang: str) -> Any:
    pack = _pack()
    if pack is None:
        raise GrammarNotInstalled(TOO_OLD)
    return pack.language_cache_only(lang)


def load_language(lang: str) -> Any:
    """Return the ``tree_sitter.Language`` for ``lang`` without network access.

    Raises ``GrammarNotInstalled`` when the grammar is not in the local cache
    or the installed pack has no cache-only loader.
    """
    try:
        return _language_cache_only(lang)
    except GrammarNotInstalled:
        raise
    except Exception as err:
        raise GrammarNotInstalled(missing_grammar_message(lang)) from err


def cache_dir() -> Optional[str]:
    """The grammar cache directory (versioned per pack release), or None."""
    try:
        pack = _pack()
        return str(pack.cache_dir()) if pack is not None else None
    except Exception:
        return None


def installed_languages() -> List[str]:
    pack = _pack()
    try:
        return sorted(pack.downloaded_languages()) if pack is not None else []
    except Exception:
        return []


def _default_languages() -> List[str]:
    """Languages privrepomap ships a tags query for and the pack knows."""
    try:
        import tree_sitter_language_pack as tslp

        known = set(tslp.manifest_languages())
    except Exception:
        known = set()
    return sorted(lang for lang in SCM_FILES if not known or lang in known)


def fetch(languages: Iterable[str]) -> int:
    """Download grammars into the language-pack cache. Network access!"""
    pack = _pack()
    if pack is None:
        raise RuntimeError(TOO_OLD)
    langs = sorted(set(languages))
    pack.download(langs)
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

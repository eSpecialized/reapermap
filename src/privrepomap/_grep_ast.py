"""grep-ast on tree-sitter-language-pack 2.x, with no network access.

grep-ast 0.9.0 (``grep_ast/tsl.py``) does ``from tree_sitter_language_pack
import get_language, get_parser``. Pack 2.x dropped ``get_parser``, so that
import fails, and its top-level ``get_language`` downloads a missing grammar.
Before grep_ast is first imported, point both names at the cache-only loader
in ``grammars``. Every privrepomap import of grep_ast goes through this module.
"""

from __future__ import annotations

from typing import Any


def _install() -> None:
    import tree_sitter_language_pack as tslp

    if getattr(tslp, "_privrepomap_offline", False):
        return
    from .grammars import load_language

    def get_parser(lang: str) -> Any:
        from tree_sitter import Parser

        return Parser(load_language(lang))

    tslp.get_language = load_language
    tslp.get_parser = get_parser
    tslp._privrepomap_offline = True


_install()

import grep_ast.grep_ast as ga  # noqa: E402
from grep_ast import TreeContext, filename_to_lang  # noqa: E402
from grep_ast.parsers import PARSERS  # noqa: E402

__all__ = ["PARSERS", "TreeContext", "filename_to_lang", "ga"]

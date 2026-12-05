"""Language detection, language families and C/C++ ``#include`` links.

Leaf module: stdlib only at import time (grep_ast is imported lazily), so the
fast query path can use it. No network access.

* ``detect_lang`` maps a file to a tree-sitter language. It extends grep_ast's
  suffix table with the C++ suffixes it lacks and decides whether a ``.h``
  header is C or C++ from its content.
* ``family`` groups languages whose identifiers can refer to one another
  (C, C++ and Objective-C share headers; JS and TS import each other).
  A reference only resolves to a definition in its own family, or through an
  interop bridge (``INTEROP``: Swift calls C through a bridging header or
  module map) when its own family has no definition of that name.
* ``include_tags`` turns ``#include "x.h"`` into graph-only link tags, so a
  header's dependents are the files that include it.
"""

from __future__ import annotations

import os
import re
from typing import List, Optional, Tuple

# Suffixes grep_ast does not know (or maps wrongly for our purposes).
EXT_LANGS = {
    ".hh": "cpp", ".hxx": "cpp", ".h++": "cpp", ".hpp": "cpp",
    ".ipp": "cpp", ".tpp": "cpp", ".inl": "cpp",
    ".cc": "cpp", ".cpp": "cpp", ".cxx": "cpp", ".c++": "cpp",
}
C_SUFFIXES = (".c", ".h") + tuple(EXT_LANGS)

_FAMILY = {
    "c": "c", "cpp": "c", "objc": "c", "arduino": "c", "cuda": "c",
    "javascript": "js", "typescript": "js", "tsx": "js",
    "gdscript": "godot",
    "java": "jvm", "kotlin": "jvm", "scala": "jvm",
    "csharp": "dotnet", "c_sharp": "dotnet",
}
# ref family -> def families it may resolve to when it has no def of its own.
INTEROP = {"swift": ("c",)}

# Synthetic, graph-only tag names (never shown as code in the map).
INCLUDE_PREFIX = "include:"
LINK_PREFIXES = ("res://", INCLUDE_PREFIX)

_SNIFF_BYTES = 65536
_COMMENTS = re.compile(r"/\*.*?\*/|//[^\n]*", re.S)
_STRINGS = re.compile(r'"(?:\\.|[^"\\\n])*"')
_CPP_MARKERS = re.compile(
    r"^[ \t]*(?:namespace\b|template[ \t]*<|using[ \t]+namespace\b"
    r"|using[ \t]+\w+[ \t]*="
    r"|(?:public|private|protected)[ \t]*:"
    r"|class[ \t]+\w+[^;()]*(?:\{|:[^:]|$))"
    r"|\w::~?\w"
    r"|\benum[ \t]+(?:class|struct)\b"
    r"|\b(?:virtual|constexpr|nullptr|noexcept|override|typename|static_assert|decltype)\b"
    r"|\boperator[ \t]*(?:[-+*/%^&|~!=<>,\[(]|new\b|delete\b|bool\b)",
    re.M)
_INCLUDE = re.compile(r'^[ \t]*#[ \t]*(?:include|import)[ \t]*[<"]([^>"\n]+)[>"]', re.M)


def family(lang: Optional[str]) -> str:
    """Language family; ``None`` (a Godot .tscn/.tres) belongs to Godot."""
    if lang is None:
        return "godot"
    return _FAMILY.get(lang, lang)


def resolves(ref_fam: str, def_fam: str, ref_fam_defines: bool) -> bool:
    """Can a reference in ``ref_fam`` mean a definition in ``def_fam``?

    ``ref_fam_defines``: the name also has a definition in ``ref_fam`` (then
    that one wins and the interop bridge is not used).
    """
    if ref_fam == def_fam:
        return True
    return not ref_fam_defines and def_fam in INTEROP.get(ref_fam, ())


def resolvable_families(def_fams) -> set:
    """Families whose references can mean some definition in ``def_fams``."""
    out = set(def_fams)
    for ref_fam, targets in INTEROP.items():
        if ref_fam not in out and any(t in def_fams for t in targets):
            out.add(ref_fam)
    return out


def is_link_name(name: str) -> bool:
    """True for synthetic path tags (``res://...``, ``include:...``)."""
    return name.startswith(LINK_PREFIXES)


def is_cpp_header(code: str) -> bool:
    """Heuristic: does this ``.h`` header use C++ syntax?"""
    text = _STRINGS.sub('""', _COMMENTS.sub("", code[:_SNIFF_BYTES]))
    return _CPP_MARKERS.search(text) is not None


def _read_head(path: str) -> str:
    try:
        with open(path, "rb") as fh:
            return fh.read(_SNIFF_BYTES).decode("utf-8", "replace")
    except OSError:
        return ""


def detect_lang(path: str, code: Optional[str] = None) -> Optional[str]:
    """tree-sitter language for ``path`` (``code`` avoids re-reading a header)."""
    ext = os.path.splitext(path)[1].lower()
    if ext in EXT_LANGS:
        return EXT_LANGS[ext]
    if ext == ".h":
        return "cpp" if is_cpp_header(code if code is not None else _read_head(path)) else "c"
    from grep_ast import filename_to_lang

    try:
        return filename_to_lang(path)
    except Exception:
        return None


def include_tags(rel_fname: str, code: str) -> List[Tuple[int, str, str]]:
    """``[(line, name, 'def'|'ref')]`` link tags for one C-family file.

    Every C-family file defines ``include:<basename>``; each ``#include``
    references ``include:<basename of the included path>``. Basenames, not
    paths: include search paths are build configuration we do not read.
    """
    out = [(1, INCLUDE_PREFIX + os.path.basename(rel_fname), "def")]
    for m in _INCLUDE.finditer(code):
        target = os.path.basename(m.group(1).strip())
        if target:
            line = code.count("\n", 0, m.start()) + 1
            out.append((line, INCLUDE_PREFIX + target, "ref"))
    return out


def is_c_family_file(path: str) -> bool:
    return path.lower().endswith(C_SUFFIXES)

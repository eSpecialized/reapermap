"""Godot project awareness: links tree-sitter cannot see inside one file.

Godot code is wired together by names and paths that live outside the
GDScript syntax tree:

* **Autoloads** (``project.godot`` ``[autoload]``) make ``Game.now()`` refer
  to ``res://scripts/game.gd`` even though that script has no ``class_name``.
* **Resource paths**: ``preload("res://...")``, ``load("res://...")``,
  ``extends "res://..."`` and any ``"res://..."`` literal point at a file.
* **Scenes / resources** (``.tscn`` / ``.tres``) attach scripts through
  ``[ext_resource path="res://..."]`` and wire signal handlers through
  ``[connection signal="..." method="..."]``.

This module turns those into ordinary def/ref tags so the existing
defs->refs graph and PageRank pick them up:

* every file inside a Godot project *defines* its own ``res://`` path,
* an autoloaded script additionally *defines* its autoload name,
* path literals and scene ext_resources *reference* ``res://`` paths,
* scene connections *reference* the signal and handler method names.

Everything here is local text parsing (regex + ``configparser``-free line
scanning). No network access is involved.
"""

from __future__ import annotations

import os
import re
from functools import lru_cache
from pathlib import Path

from .filescan import read_text
from typing import Dict, List, Optional, Tuple

PROJECT_FILE = "project.godot"
RES_PREFIX = "res://"

# Files whose Godot links we extract.
GDSCRIPT_SUFFIXES = (".gd",)
RESOURCE_SUFFIXES = (".tscn", ".tres", ".escn")
GODOT_SUFFIXES = GDSCRIPT_SUFFIXES + RESOURCE_SUFFIXES + (".gdshader", ".gdshaderinc")

# "res://..." literal inside a script (single or double quotes).
_RES_LITERAL_RE = re.compile(r"""["'](res://[^"'\s]+)["']""")
# [ext_resource ... path="res://..." ...]
_EXT_RESOURCE_RE = re.compile(r'^\[ext_resource\b[^\]]*\bpath="(res://[^"]+)"')
# [connection signal="x" from="..." to="..." method="y" ...]
_CONNECTION_RE = re.compile(r"^\[connection\b([^\]]*)\]")
_ATTR_RE = re.compile(r'\b(signal|method)="([^"]+)"')

# (line, name, kind) triples; repomap wraps them in its Tag type.
GodotTag = Tuple[int, str, str]


def is_godot_file(fname: str) -> bool:
    return fname.endswith(GODOT_SUFFIXES)


def is_link_name(name: str) -> bool:
    """True for synthetic path tags (``res://...``), which are graph-only."""
    return name.startswith(RES_PREFIX)


# Not memoized: adding or removing a project.godot must be seen by a
# long-running (MCP) process on its next scan.
def _project_root_for_dir(dirpath: str, boundary: Optional[Path] = None) -> Optional[str]:
    current = Path(dirpath)
    for candidate in (current, *current.parents):
        if boundary is not None and not candidate.is_relative_to(boundary):
            break
        marker = candidate / PROJECT_FILE
        if marker.is_file() and (boundary is None or not marker.is_symlink()):
            return str(candidate)
    return None


def find_project_root(fname: str, boundary: Optional[Path] = None) -> Optional[str]:
    """Return the nearest ancestor directory holding ``project.godot``."""
    return _project_root_for_dir(str(Path(fname).resolve().parent), boundary)


def res_path(fname: str, project_root: str) -> Optional[str]:
    """Return ``res://`` path for ``fname`` relative to ``project_root``."""
    try:
        rel = Path(fname).resolve().relative_to(Path(project_root))
    except ValueError:
        return None
    return RES_PREFIX + rel.as_posix()


def _normalize_res(path: str) -> str:
    """Drop sub-resource suffixes (``res://a.tscn::1``) and trailing slashes."""
    return path.split("::", 1)[0].rstrip("/")


@lru_cache(maxsize=64)
def _parse_autoloads(project_file: str, mtime: float) -> Dict[str, str]:
    """Map autoload res path -> autoload name from ``project.godot``."""
    del mtime  # cache key only
    result: Dict[str, str] = {}
    # Guarded reader: honours MAX_FILE_BYTES like every other repo read.
    text = read_text(project_file)
    if not text:
        return result
    in_section = False
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("["):
            in_section = line == "[autoload]"
            continue
        if not in_section or "=" not in line or line.startswith(";"):
            continue
        name, _, value = line.partition("=")
        value = value.strip().strip('"').lstrip("*")
        name = name.strip()
        if name and value.startswith(RES_PREFIX):
            result[_normalize_res(value)] = name
    return result


def autoloads(project_root: str) -> Dict[str, str]:
    """Return ``{res_path: autoload_name}`` for a Godot project root."""
    project_file = os.path.join(project_root, PROJECT_FILE)
    try:
        mtime = os.path.getmtime(project_file)
    except OSError:
        return {}
    return _parse_autoloads(project_file, mtime)


def extract_tags(fname: str, code: str, boundary: Optional[Path] = None) -> List[GodotTag]:
    """Extract Godot link tags for one file (empty outside Godot projects)."""
    if not is_godot_file(fname):
        return []
    root = find_project_root(fname, boundary)
    if root is None:
        return []

    tags: List[GodotTag] = []
    own = res_path(fname, root)
    if own:
        tags.append((1, own, "def"))
        autoload_name = autoloads(root).get(own)
        if autoload_name:
            tags.append((_first_code_line(code), autoload_name, "def"))

    if fname.endswith(RESOURCE_SUFFIXES):
        tags.extend(_resource_refs(code))
    else:
        for lineno, line in enumerate(code.splitlines(), start=1):
            stripped = line.lstrip()
            if stripped.startswith("#"):
                continue
            for match in _RES_LITERAL_RE.finditer(line):
                tags.append((lineno, _normalize_res(match.group(1)), "ref"))
    return tags


def _first_code_line(code: str) -> int:
    """Line of ``class_name``/``extends`` (else 1) to anchor an autoload def."""
    for lineno, line in enumerate(code.splitlines()[:40], start=1):
        if line.startswith(("class_name", "extends")):
            return lineno
    return 1


def _resource_refs(code: str) -> List[GodotTag]:
    tags: List[GodotTag] = []
    for lineno, line in enumerate(code.splitlines(), start=1):
        if not line.startswith("["):
            continue
        ext = _EXT_RESOURCE_RE.match(line)
        if ext:
            tags.append((lineno, _normalize_res(ext.group(1)), "ref"))
            continue
        conn = _CONNECTION_RE.match(line)
        if conn:
            for _key, value in _ATTR_RE.findall(conn.group(1)):
                tags.append((lineno, value, "ref"))
    return tags

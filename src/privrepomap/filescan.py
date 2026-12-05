"""Privacy-respecting repository file scanning.

Walks a repository and yields source files to consider for the map while:

* respecting ``.gitignore`` (including nested ``.gitignore`` files) via ``pathspec``
  with early directory pruning and a practical prefix-based collector,
* skipping secret files (``.env``, ``*.pem``, ``id_rsa``, ``*.key``,
  ``credentials*``, ``.aws`` …),
* skipping binary and oversized files,
* skipping VCS / build / dependency directories (expanded SKIP list + globs,
  case-insensitive on macOS).

Reading files is also centralized here so size limits are enforced before any
content is loaded into memory.
"""

from __future__ import annotations

import fnmatch
import os
from pathlib import Path
from typing import List, Optional, Set, Tuple

try:
    import pathspec
except ImportError:  # pragma: no cover - dependency is declared in pyproject
    pathspec = None  # type: ignore

# Directories never worth scanning (case-insensitive match on macOS/Windows).
SKIP_DIRS = {
    ".git", ".hg", ".svn",
    "node_modules", "__pycache__", "venv", ".venv", "env",
    ".mypy_cache", ".pytest_cache", ".ruff_cache",
    "dist", "build", "Build", ".eggs", ".tox",
    ".idea", ".vscode",
    # Xcode / Swift / Apple build artifacts (review: Derived*, .claude/worktrees, etc.)
    "DerivedData", "DerivedSources", "xcuserdata", "xcshareddata",
    "Pods", "Carthage", ".swiftpm",
    # Agent / worktree pollution
    ".claude", "worktrees",
    # Other common build / packaging / env dirs
    ".build", "target", "out", "bin", "obj",
    ".next", ".nuxt", ".svelte-kit", "coverage", ".coverage", "htmlcov",
    "tmp", "temp", "logs", ".gradle", ".mvn", "vendor", "third_party",
    ".direnv", ".devenv", "result", "dist-newstyle",
    # Godot editor caches (Godot 4 / Godot 3). Hidden-dir pruning already
    # covers them; listed explicitly so intent survives refactors.
    ".godot", ".import",
    # privrepomap's own persistent index.
    ".privrepomap",
}

_SKIP_DIRS_LOWER: Set[str] = {s.lower() for s in SKIP_DIRS}

# Glob patterns for additional directory pruning (fnmatch, case-insensitive in practice).
SKIP_DIR_GLOBS: List[str] = [
    "Derived*",
    "*.xcworkspace",
    "*.xcodeproj",
    "*.build",
    "build-*",
]

# Design note on ignore strategy (defense in depth for Xcode/Swift and similar trees):
# 1. SKIP_DIRS + SKIP_DIR_GLOBS + case-folded matching: fast, unconditional prune of
#    conventional junk (build/, DerivedData/, .claude/, Pods/, etc.). Catches the
#    majority of pollution even when the project has no .gitignore or the user
#    calls with respect_gitignore=False.
# 2. .gitignore (via pathspec): user policy. We now load root + nested files,
#    rewrite nested patterns with directory prefixes, and apply the resulting
#    spec both for early *directory* pruning (huge perf win) and per-file filtering.
# 3. Secret/size/binary checks are always applied (is_secret_file, read_text, etc.).
# The combination makes the default experience much quieter on real projects
# while still allowing callers to pass explicit other_files for full control.

# Filenames / patterns that indicate secrets — always skipped.
SECRET_BASENAMES = {
    ".env",
    "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519",
    ".npmrc", ".pypirc", ".netrc",
    # Godot 4 keeps export keystore passwords here (normally under .godot/).
    "export_credentials.cfg",
}
SECRET_PREFIXES = ("credentials", ".env.")
SECRET_SUFFIXES = (".pem", ".key", ".pfx", ".p12", ".keystore", ".jks")
# ``.env.example`` is safe (no real secrets) and conventionally useful.
SECRET_ALLOWLIST = {".env.example", ".env.sample", ".env.template"}

# Generated metadata sidecars with no structural value (Godot import/uid files).
SKIP_FILE_SUFFIXES = (".import", ".uid")

# Skip files larger than this (bytes) to avoid loading generated/blob content.
MAX_FILE_BYTES = 1_000_000

# Cache directory created by this tool — never scan it.
TAGS_CACHE_PREFIX = ".repomap.tags.cache."


def find_checkout(start: str) -> Optional[Path]:
    """Find the nearest Git checkout, including worktrees and submodules."""
    directory = Path(start).resolve()
    if directory.is_dir():
        for candidate in (directory, *directory.parents):
            marker = candidate / ".git"
            if marker.is_dir() or marker.is_file():
                return candidate
    return None


def is_secret_file(name: str) -> bool:
    """Return True if ``name`` (a basename) looks like a secret file."""
    if name in SECRET_ALLOWLIST:
        return False
    if name in SECRET_BASENAMES:
        return True
    if name.startswith(SECRET_PREFIXES):
        return True
    if name.endswith(SECRET_SUFFIXES):
        return True
    return False


# Directory names that signal a test tree.
_TEST_DIR_NAMES = {"test", "tests", "testing", "__tests__", "spec", "specs"}

# Common English words ending in "test"/"tests" that are not test files.
_TEST_STEM_DENYLIST = {
    "latest", "fastest", "greatest", "contest", "contests",
    "protest", "protests", "request", "requests", "manifest",
    "manifests", "suggest", "interest", "interests", "harvest",
}


def is_test_path(rel_path: str) -> bool:
    """Heuristically decide whether ``rel_path`` is a test file/directory.

    Used to de-prioritize (not exclude) test files in identifier search and to
    power the optional source-only scan mode. Matching is best-effort across
    common conventions: ``Tests/`` directories, ``*Tests.swift``, ``test_*.py``,
    ``*_test.go``, ``*.spec.ts``, ``*.test.js``, etc.
    """
    p = rel_path.replace("\\", "/").lower()
    segments = [s for s in p.split("/") if s]
    if not segments:
        return False

    for seg in segments[:-1]:
        if seg in _TEST_DIR_NAMES:
            return True
        if seg.endswith("tests") and seg not in _TEST_STEM_DENYLIST:
            return True

    name = segments[-1]
    stem = name.rsplit(".", 1)[0]
    if ".spec." in name or ".test." in name:
        return True
    if stem.startswith("test_"):
        return True
    if stem in _TEST_STEM_DENYLIST:
        return False
    if stem.endswith("_test") or stem.endswith("test") or stem.endswith("tests"):
        return True
    return False


def _looks_binary(path: str) -> bool:
    """Heuristically detect binary files by sniffing for NUL bytes."""
    try:
        with open(path, "rb") as fh:
            chunk = fh.read(8192)
    except OSError:
        return True
    return b"\x00" in chunk


def _collect_gitignore_patterns(root: Path) -> List[str]:
    """Collect patterns from the root .gitignore plus all nested .gitignore files.

    Nested patterns are rewritten with a directory prefix so that a single
    PathSpec (matched against relpaths from the repo root) implements the
    intended gitignore semantics for the common case of whole-directory ignores
    (``build/``, ``DerivedData/``, etc.) placed in subdirectories.

    This is a practical, best-effort implementation rather than a perfect
    clone of git's negation/ancestor stacking rules. It is sufficient to
    respect the .gitignore files that real projects (including Xcode/Swift ones)
    actually use to hide build artifacts.
    """
    if pathspec is None:
        return []

    patterns: List[str] = []

    # Always-ignore patterns (cache + secrets) — these apply globally even if
    # the project has no .gitignore at all. They are intentionally not prefixed.
    always_patterns = [
        f"{TAGS_CACHE_PREFIX}*/",
        ".env",
        "*.pem",
        "*.key",
        "id_rsa*",
        "credentials*",
    ]
    patterns.extend(always_patterns)

    # Find every .gitignore under root, using a pruned walk so we don't waste
    # time (or risk reading secrets) inside build/ or node_modules trees.
    gitignore_files: List[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [
            d for d in dirnames
            if d.lower() not in _SKIP_DIRS_LOWER
            and not any(fnmatch.fnmatch(d, g) or fnmatch.fnmatch(d.lower(), g.lower()) for g in SKIP_DIR_GLOBS)
            and not d.startswith(TAGS_CACHE_PREFIX)
            and not (d.startswith(".") and d not in {".github"})
        ]
        if ".gitignore" in filenames:
            gitignore = Path(dirpath) / ".gitignore"
            if not gitignore.is_symlink() and gitignore.is_file():
                gitignore_files.append(gitignore)

    for gi_path in gitignore_files:
        try:
            lines = gi_path.read_text(encoding="utf-8", errors="ignore").splitlines()
        except OSError:
            continue

        # Compute the directory prefix for this .gitignore (relative to root).
        try:
            rel_dir = gi_path.parent.relative_to(root)
            prefix = str(rel_dir).replace(os.sep, "/") if str(rel_dir) != "." else ""
        except ValueError:
            prefix = ""

        for raw in lines:
            p = raw.strip()
            if not p or p.startswith("#"):
                continue
            is_neg = p.startswith("!")
            if is_neg:
                p = p[1:].strip()
            if p.startswith("/"):
                p = p[1:]
            if prefix:
                # Prefix subdir patterns. Keep **/ patterns as-is (they are already global-ish).
                if not p.startswith("**/"):
                    p = f"{prefix}/{p}"
            if is_neg:
                p = "!" + p
            patterns.append(p)

    return patterns


def _load_gitignore(root: Path) -> Optional["pathspec.PathSpec"]:
    """Load gitignore patterns from the repo root and all nested .gitignore files.

    Returns a single PathSpec that can be used with relpaths from ``root``.
    The collected patterns include the project's own ignores plus our own
    always-ignore rules for the tags cache and common secret files.
    """
    if pathspec is None:
        return None
    patterns = _collect_gitignore_patterns(root)
    if not patterns:
        return None
    return pathspec.PathSpec.from_lines("gitignore", patterns)


def _matches_any_glob(rel_path: str, basename: str, globs: List[str]) -> bool:
    """True if the relative path or basename matches any fnmatch glob."""
    return any(
        fnmatch.fnmatch(rel_path, g) or fnmatch.fnmatch(basename, g)
        for g in globs
    )


def _keep_dir(d: str, current: str, root: Path, spec) -> bool:
    """Shared directory-pruning rule for every repo walk."""
    if d.lower() in _SKIP_DIRS_LOWER:
        return False
    if any(fnmatch.fnmatch(d, g) or fnmatch.fnmatch(d.lower(), g.lower()) for g in SKIP_DIR_GLOBS):
        return False
    if d.startswith(TAGS_CACHE_PREFIX):
        return False
    if d.startswith(".") and d not in {".github"}:
        return False
    if spec is not None:
        rel = os.path.relpath(os.path.join(current, d), root).replace(os.sep, "/")
        if spec.match_file(rel) or spec.match_file(rel + "/"):
            return False
    return True


def walk_indexable(directory: str, suffixes: Tuple[str, ...]):
    """Walk for the persistent index: only files with one of ``suffixes``.

    Applies the same guards as :func:`find_src_files` (skip dirs, .gitignore,
    secrets, size cap, binary sniff), but filters by suffix *first*, which
    skips the expensive per-file gitignore match and binary sniff for the
    images/audio/docs that dominate game repos.

    Returns ``(files, dirs, watch)``: absolute file paths, every directory
    walked (its mtime changes when entries are added/removed), and the
    .gitignore / project.godot files whose edits must trigger a rescan.
    """
    root = Path(directory).resolve()
    spec = _load_gitignore(root)
    files: List[str] = []
    dirs: List[str] = []
    watch: List[str] = []
    for current, dnames, fnames in os.walk(root):
        dnames[:] = [d for d in dnames if _keep_dir(d, current, root, spec)]
        dirs.append(current)
        for fname in fnames:
            if fname in (".gitignore", "project.godot"):
                watch.append(os.path.join(current, fname))
            if not fname.lower().endswith(suffixes):
                continue
            if is_secret_file(fname) or fname.endswith(SKIP_FILE_SUFFIXES):
                continue
            abs_path = os.path.join(current, fname)
            if os.path.islink(abs_path):
                continue  # never follow file symlinks (target may be outside/ignored)
            if spec is not None and spec.match_file(os.path.relpath(abs_path, root)):
                continue
            try:
                too_big = os.path.getsize(abs_path) > MAX_FILE_BYTES
            except OSError:
                continue
            if too_big or _looks_binary(abs_path):
                # Not indexed now, but watched: an in-place rewrite into valid
                # source changes its mtime and triggers a rescan.
                watch.append(abs_path)
                continue
            files.append(abs_path)
    return files, dirs, watch


def is_index_candidate(abs_path: str, root: str, suffixes: Tuple[str, ...],
                       spec=False) -> bool:
    """Would :func:`walk_indexable` include this single file? (hook fast path)"""
    if os.path.islink(abs_path):
        return False
    rootp = Path(root).resolve()
    try:
        rel = Path(abs_path).resolve().relative_to(rootp)
    except ValueError:
        return False
    name = rel.name
    if not name.lower().endswith(suffixes) or is_secret_file(name):
        return False
    if name.endswith(SKIP_FILE_SUFFIXES):
        return False
    if spec is False:  # not supplied by the caller
        spec = _load_gitignore(rootp)
    cur = str(rootp)
    for part in rel.parts[:-1]:
        if not _keep_dir(part, cur, rootp, spec):
            return False
        cur = os.path.join(cur, part)
    if spec is not None and spec.match_file(rel.as_posix()):
        return False
    try:
        if os.path.getsize(abs_path) > MAX_FILE_BYTES:
            return False
    except OSError:
        return False
    return not _looks_binary(abs_path)


def find_src_files(
    directory: str,
    respect_gitignore: bool = True,
    include_globs: Optional[List[str]] = None,
    exclude_globs: Optional[List[str]] = None,
    source_only: bool = False,
    max_files: Optional[int] = None,
) -> List[str]:
    """Return absolute paths of scannable source files under ``directory``.

    Single files are returned directly (after the secret check). Directories
    are walked with the skip rules above applied, including ``.gitignore``
    (root + nested, with directory pruning), the expanded SKIP list + globs
    (Xcode, build, worktree, etc., case-folded), binary sniffing, the size cap,
    secret files, and the local repo-map cache directory. This is the main
    discovery boundary used by the CLI and MCP server.

    Optional caller-supplied narrowing (applied on top of, never bypassing, the
    privacy/skip guards above):

    * ``include_globs`` — when non-empty, keep only files whose relative path or
      basename matches at least one fnmatch pattern.
    * ``exclude_globs`` — drop files whose relative path or basename matches any
      pattern.
    * ``source_only`` — drop files classified as tests by :func:`is_test_path`.
    * ``max_files`` — stop once this many eligible files have been found.
    """
    include_globs = include_globs or None
    exclude_globs = exclude_globs or None

    if os.path.isfile(directory):
        name = os.path.basename(directory)
        if is_secret_file(name):
            return []
        if source_only and is_test_path(name):
            return []
        if include_globs and not _matches_any_glob(name, name, include_globs):
            return []
        if exclude_globs and _matches_any_glob(name, name, exclude_globs):
            return []
        return [os.path.abspath(directory)]

    if not os.path.isdir(directory):
        return []

    root = Path(directory).resolve()
    spec = _load_gitignore(root) if respect_gitignore else None

    src_files: List[str] = []
    for current, dirs, files in os.walk(root):
        # Prune skip dirs and hidden dirs (but keep walking the root itself).
        # Case-folded + glob support catches macOS Xcode "Build/", "DerivedData", etc.
        # Also prune directories matched by .gitignore (root + nested via the spec)
        # so we never descend into huge ignored build/ or DerivedData/ trees.
        dirs[:] = [d for d in dirs if _keep_dir(d, current, root, spec)]

        for fname in files:
            if is_secret_file(fname):
                continue
            if fname.endswith(SKIP_FILE_SUFFIXES):
                continue
            abs_path = os.path.join(current, fname)
            if os.path.islink(abs_path) or not os.path.isfile(abs_path):
                continue
            rel_path = os.path.relpath(abs_path, root)
            rel_norm = rel_path.replace(os.sep, "/")

            if spec is not None and spec.match_file(rel_path):
                continue

            if source_only and is_test_path(rel_norm):
                continue
            if include_globs and not _matches_any_glob(rel_norm, fname, include_globs):
                continue
            if exclude_globs and _matches_any_glob(rel_norm, fname, exclude_globs):
                continue

            try:
                if os.path.getsize(abs_path) > MAX_FILE_BYTES:
                    continue
            except OSError:
                continue

            if _looks_binary(abs_path):
                continue

            src_files.append(abs_path)
            if max_files is not None and len(src_files) >= max_files:
                return src_files

    return src_files


def read_text(filename: str, encoding: str = "utf-8", silent: bool = True) -> Optional[str]:
    """Read text from ``filename`` with size and error guards.

    Returns ``None`` on any failure (missing, too large, decode error). Secret
    files are refused even if requested directly. Repository content reads are
    routed through this helper by default so scanner and parser paths share the
    same privacy limits.
    """
    name = os.path.basename(filename)
    if is_secret_file(name):
        return None
    try:
        if os.path.getsize(filename) > MAX_FILE_BYTES:
            return None
        return Path(filename).read_text(encoding=encoding, errors="ignore")
    except (FileNotFoundError, IsADirectoryError, OSError, UnicodeError):
        if not silent:
            print(f"Error reading {filename}")
        return None

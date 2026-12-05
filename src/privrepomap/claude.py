"""Claude Code integration: hooks + per-repo installer.

privrepomap hook session-start
    SessionStart hook. Refreshes the index and prints a compact orientation
    (index size, most central files with their key symbols, the navigation
    commands) as additionalContext.

privrepomap hook session-start --plugin
privrepomap hook post-edit --plugin
    Same, as run by the user-wide Claude Code plugin. Plugin mode stays silent
    when the repo's .claude/settings.json or settings.local.json already runs
    the claude-install hooks (so nothing runs twice), and session-start only
    builds an index inside a Git checkout or where .privrepomap/ already exists,
    so opening Claude Code in ~ or Downloads does not scan it.

privrepomap hook post-edit
    PostToolUse hook for Edit|Write|MultiEdit|NotebookEdit. Re-indexes just
    the edited file so the next query is current without a rescan.

privrepomap claude-install [--root DIR] [--dry-run]
    Merges both hooks into DIR/.claude/settings.json, writes the
    .claude/skills/privrepomap/SKILL.md skill, adds .privrepomap/ to
    DIR/.gitignore and builds the index.

Hooks never fail a tool call: every error is swallowed (exit 0), and the
installed commands are guarded with "command -v privrepomap" so a teammate
without privrepomap installed sees nothing. Hook stdout is the hook protocol
channel; diagnostics go to stderr. No network access.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import List, Optional

from .index import INDEX_DIRNAME, Index, find_root
from .redact import redact

HOOK_MARK = "privrepomap hook"
SESSION_CMD = "command -v privrepomap >/dev/null 2>&1 && privrepomap hook session-start || true"
EDIT_CMD = "command -v privrepomap >/dev/null 2>&1 && privrepomap hook post-edit || true"
EDIT_MATCHER = "Edit|Write|MultiEdit|NotebookEdit"
MAX_CONTEXT_CHARS = 6000

USAGE = """\
Code navigation (privrepomap, offline index; ~50 ms per query, exact
definitions/references - no comment, string or asset noise). Prefer these over
grep/rg for code symbols; use rg for free text, strings, comments and non-code files:
  privrepomap find <name>           definitions (substring; --exact, --kind class,struct,signal)
  privrepomap refs <name>           every reference (--kind call,type,inherits,emit,connect,load,arg)
  privrepomap callers <name>        call / signal emit / connect sites with enclosing function
  privrepomap callees <name>        what a function calls, resolved to file:line
  privrepomap impls <type>          subclasses, protocol conformers, Godot extends, extensions
  privrepomap outline <file>        definitions in one file
  privrepomap context <name>        source + members + callers + callees (use before editing)
  privrepomap impact <file|name>    files likely affected by a change
Add --json for structured output. Type.member narrows find/context/callees
(e.g. Viking._ready); refs/callers match by name only."""

SKILL_MD = """---
name: privrepomap
description: Fast offline code navigation for this repo (Swift, GDScript/Godot, Python, JavaScript, C, C++). Use to find where a function/class/signal/protocol is defined, who calls or emits it, what it calls, what extends or conforms to it, or what a change would affect - instead of grep/rg for code symbols.
---

# privrepomap - code navigation

A local SQLite index of definitions and references (tree-sitter), refreshed
automatically (SessionStart hook + after every Edit/Write). Queries take tens of
milliseconds and return exact symbol hits with file:line, kind, and enclosing
function - no matches from comments, strings, .import/.uid sidecars or assets.

## When to use what

| Question | Command |
|---|---|
| Where is X defined? | privrepomap find X (add --exact, --kind class,struct,protocol,signal) |
| Who uses X? | privrepomap refs X |
| Who calls / emits / connects X? | privrepomap callers X |
| What does X call? | privrepomap callees X |
| What extends / conforms to / extends-in-Godot X? | privrepomap impls X |
| What is in this file? | privrepomap outline path/to/file |
| Everything needed before editing X | privrepomap context X |
| What might break if I change this file/symbol? | privrepomap impact path-or-name |
| Ranked overview of the repo | privrepomap map --map-tokens 2048 |

Qualify ambiguous names with their type: privrepomap context Player._ready.
Use --json when you want to post-process results.

## Godot specifics

- class_name, inner classes, func, signal, const, enum, member var/@export are definitions.
- extends Foo shows up in impls Foo; sig.emit() / emit_signal("sig") are emit refs;
  sig.connect(cb) and scene [connection]s are connect refs (callers finds them).
- preload/load("res://...") and .tscn ext_resources are load refs:
  privrepomap refs res://scripts/player.gd finds every scene/script using that file.
- Autoload names from project.godot resolve to their script.

## Swift specifics

- class / struct / enum / actor / protocol / extension / typealias / case / init are
  reported with their real kind; methods carry their container (Type.method).
- impls P lists conformers, subclasses and extensions of P.

## When to use rg instead

Free-text search, string literals, comments, docs, config/JSON, and languages the
index does not cover (see privrepomap stats). If privrepomap reports "(no results)"
for something you expect to exist, fall back to rg.
"""


def _read_stdin_json() -> dict:
    try:
        data = sys.stdin.read()
        return json.loads(data) if data.strip() else {}
    except Exception:
        return {}


def _project_root(payload: dict) -> Path:
    start = os.environ.get("CLAUDE_PROJECT_DIR") or payload.get("cwd") or os.getcwd()
    return find_root(start)


def session_context(ix: Index, top_files: int = 12, per_file: int = 8) -> str:
    s = ix.stats()
    if not s["files"]:
        return ""
    langs = ", ".join(f"{k} {v}" for k, v in s["languages"].items())
    parts = [f"privrepomap index: {s['files']} files ({langs}), {s['symbols']} symbols, "
             f"{s['refs']} references.", USAGE, "", "Most central files (PageRank) and key symbols:"]
    rows = ix.conn.execute(
        "SELECT id, path FROM files WHERE lang IS NOT NULL ORDER BY rank DESC LIMIT ?",
        (top_files,)).fetchall()
    for fid, path in rows:
        syms = ix.conn.execute(
            "SELECT name, kind FROM symbols WHERE file_id=? AND kind IN "
            "('class','struct','protocol','interface','enum','actor','extension','signal',"
            "'function','method','autoload') ORDER BY "
            "CASE WHEN kind IN ('class','struct','protocol','interface','enum','actor','autoload') "
            "THEN 0 WHEN kind='signal' THEN 1 ELSE 2 END, line LIMIT ?",
            (fid, per_file)).fetchall()
        names = ", ".join(f"{n}" if k in ("function", "method") else f"{n} ({k})" for n, k in syms)
        parts.append(f"  {path}: {names}")
    missing = s["missing_grammar_files"]
    if missing:
        parts.append(f"(Some files are not indexed - grammar not installed, e.g. {missing[0]}.)")
    text = "\n".join(parts)
    return redact(text[:MAX_CONTEXT_CHARS])


def repo_has_install_hooks(root: Path) -> bool:
    """True when the repo's own Claude settings already run the claude-install hooks."""
    for name in ("settings.json", "settings.local.json"):
        try:
            settings = json.loads((root / ".claude" / name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        hooks = settings.get("hooks") if isinstance(settings, dict) else None
        for groups in (hooks or {}).values() if isinstance(hooks, dict) else ():
            for group in groups if isinstance(groups, list) else ():
                for h in (group.get("hooks") or []) if isinstance(group, dict) else ():
                    if isinstance(h, dict) and HOOK_MARK in str(h.get("command", "")):
                        return True
    return False


def _plugin_may_index(root: Path) -> bool:
    """Plugin mode indexes only a Git checkout or an already-indexed directory."""
    return (root / ".git").exists() or (root / INDEX_DIRNAME).is_dir()


def hook_session_start(plugin: bool = False) -> int:
    payload = _read_stdin_json()
    try:
        root = _project_root(payload)
        if plugin and (repo_has_install_hooks(root) or not _plugin_may_index(root)):
            return 0  # repo's own hook handles it, or not a checkout: don't scan
        ix = Index(str(root))
        try:
            ix.refresh()
            ctx = session_context(ix)
        finally:
            ix.close()
    except Exception as exc:  # never break session start
        sys.stderr.write(f"privrepomap: session-start skipped: {exc}\n")
        return 0
    if ctx:
        sys.stdout.write(json.dumps({"hookSpecificOutput": {
            "hookEventName": "SessionStart", "additionalContext": ctx}}))
    return 0


def _edited_paths(payload: dict) -> List[str]:
    ti = payload.get("tool_input") or {}
    paths = []
    for key in ("file_path", "notebook_path", "path"):
        if isinstance(ti.get(key), str):
            paths.append(ti[key])
    for e in ti.get("edits") or []:
        if isinstance(e, dict) and isinstance(e.get("file_path"), str):
            paths.append(e["file_path"])
    base = payload.get("cwd") or os.getcwd()
    return [p if os.path.isabs(p) else os.path.join(base, p) for p in paths]


def hook_post_edit(plugin: bool = False) -> int:
    payload = _read_stdin_json()
    try:
        paths = _edited_paths(payload)
        if not paths:
            return 0
        root = _project_root(payload)
        if plugin and repo_has_install_hooks(root):
            return 0  # the repo's own post-edit hook re-indexes
        if not (root / INDEX_DIRNAME).is_dir():
            return 0  # not installed here; don't create an index from a hook
        ix = Index(str(root))
        try:
            ix.update_paths(paths)
        finally:
            ix.close()
    except Exception as exc:
        sys.stderr.write(f"privrepomap: post-edit skipped: {exc}\n")
    return 0


def hook_main(argv: List[str]) -> int:
    which = argv[0] if argv else ""
    if which == "session-start":
        return hook_session_start(plugin="--plugin" in argv[1:])
    if which == "post-edit":
        return hook_post_edit(plugin="--plugin" in argv[1:])
    sys.stderr.write("usage: privrepomap hook session-start|post-edit\n")
    return 0


# ---- installer ---------------------------------------------------------------

def _merge_hooks(settings: dict) -> dict:
    hooks = settings.setdefault("hooks", {})

    def strip(event: str) -> list:
        kept = []
        for group in hooks.get(event, []):
            inner = [h for h in group.get("hooks", []) if HOOK_MARK not in h.get("command", "")]
            if inner:
                kept.append({**group, "hooks": inner})
        return kept

    ss = strip("SessionStart")
    ss.append({"hooks": [{"type": "command", "command": SESSION_CMD, "timeout": 60}]})
    hooks["SessionStart"] = ss
    pe = strip("PostToolUse")
    pe.append({"matcher": EDIT_MATCHER,
               "hooks": [{"type": "command", "command": EDIT_CMD, "timeout": 15}]})
    hooks["PostToolUse"] = pe
    return settings


def _gitignore_has(path: Path) -> bool:
    if not path.exists():
        return False
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        if line.strip().rstrip("/").lstrip("/") in (INDEX_DIRNAME, f"**/{INDEX_DIRNAME}"):
            return True
    return False


def install(root: Path, dry_run: bool = False, build: bool = True) -> List[str]:
    actions: List[str] = []
    settings_path = root / ".claude" / "settings.json"
    settings = {}
    if settings_path.exists():
        try:
            settings = json.loads(settings_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as err:
            raise SystemExit(f"{settings_path} is not valid JSON ({err}); not modifying it")
    new_settings = _merge_hooks(json.loads(json.dumps(settings)))
    if new_settings != settings:
        actions.append(f"update {settings_path} (SessionStart + PostToolUse hooks)")
        if not dry_run:
            settings_path.parent.mkdir(parents=True, exist_ok=True)
            settings_path.write_text(json.dumps(new_settings, indent=2) + "\n", encoding="utf-8")

    skill = root / ".claude" / "skills" / "privrepomap" / "SKILL.md"
    if not skill.exists() or skill.read_text(encoding="utf-8") != SKILL_MD:
        actions.append(f"write {skill}")
        if not dry_run:
            skill.parent.mkdir(parents=True, exist_ok=True)
            skill.write_text(SKILL_MD, encoding="utf-8")

    gi = root / ".gitignore"
    if not _gitignore_has(gi):
        actions.append(f"append {INDEX_DIRNAME}/ to {gi}")
        if not dry_run:
            existing = gi.read_text(encoding="utf-8") if gi.exists() else ""
            sep = "" if not existing or existing.endswith("\n") else "\n"
            gi.write_text(existing + sep + "\n# privrepomap local code index\n"
                          f"{INDEX_DIRNAME}/\n", encoding="utf-8")

    if build and not dry_run:
        ix = Index(str(root))
        try:
            st = ix.refresh(full=True)
            s = ix.stats()
        finally:
            ix.close()
        actions.append(f"indexed {s['files']} files, {s['symbols']} symbols, {s['refs']} refs "
                       f"in {st['ms']} ms")
    return actions


def install_main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="privrepomap claude-install",
                                 description="Install privrepomap hooks + skill into a repo.")
    ap.add_argument("--root", help="repository root (default: nearest .git)")
    ap.add_argument("--dry-run", action="store_true", help="show what would change")
    ap.add_argument("--no-index", action="store_true", help="don't build the index now")
    args = ap.parse_args(argv)
    root = Path(args.root).resolve() if args.root else find_root()
    for a in install(root, dry_run=args.dry_run, build=not args.no_index):
        print(("would " if args.dry_run else "") + a)
    if not args.dry_run:
        import shutil

        if shutil.which("privrepomap") is None:
            print("note: privrepomap is not on PATH; the hooks are no-ops until it is "
                  "(install it with `uv tool install --python 3.13 "
                  "git+https://github.com/eSpecialized/reapermap`, then `uv tool update-shell` "
                  "if needed)", file=sys.stderr)
    return 0

"""Fast code-navigation subcommands backed by the persistent index.

    privrepomap find <name>        definitions (substring / glob / --exact)
    privrepomap refs <name>        every reference (exact name)
    privrepomap callers <name>     call / emit / connect sites + enclosing function
    privrepomap callees <name>     what a function calls, resolved to definitions
    privrepomap impls <type>       subclasses, conformers, Godot "extends", extensions
    privrepomap outline <file>     definitions in one file
    privrepomap context <name>     definition source + callers + callees
    privrepomap impact <file|name> files likely affected by changing it
    privrepomap index | stats | map
    privrepomap hook session-start|post-edit     (Claude Code hooks)
    privrepomap claude-install                   (write hooks + skill into a repo)
    privrepomap setup [--check]                  (fetch grammars, register MCP hosts)

This module only imports the stdlib, the index and the redactor, so a warm
query is a fresh Python process + a few hundred stat() calls + one SQL query.
Everything printed goes through redact(). No network access.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Sequence

from .grammars import missing_grammar_message
from .index import Index, find_root
from .langs import (BRIDGE_DEF_KINDS, BRIDGE_REF_KINDS, family, is_link_name,
                    resolvable_families, resolves)
from .redact import redact, redact_keep_lines

COMMANDS = (
    "find", "refs", "callers", "callees", "impls", "outline", "context",
    "impact", "index", "stats", "map", "hook", "claude-install", "setup",
)

KIND_PRIORITY = {
    "class": 0, "struct": 0, "protocol": 0, "interface": 0, "enum": 0, "actor": 0,
    "autoload": 0, "typealias": 1, "extension": 1, "signal": 1, "namespace": 1,
    "function": 2, "method": 2, "constructor": 2, "destructor": 2,
    "constant": 3, "case": 3, "macro": 3, "variable": 3, "prototype": 3,
    "property": 4, "resource": 5, "file": 5,
}
CALL_KINDS = ("call", "emit", "connect")
CALLABLE_KINDS = ("function", "method", "constructor", "destructor", "signal")
# Graph-only symbols: hidden from find/outline/context unless asked for by path.
LINK_KINDS = ("resource", "file")
TYPE_KINDS = ("class", "struct", "protocol", "interface", "enum", "actor", "extension")


def _out(line: str = "") -> None:
    sys.stdout.write(redact(line) + "\n")


def _err(msg: str) -> None:
    sys.stderr.write(f"privrepomap: {msg}\n")


def _is_test(path: str) -> bool:
    from .filescan import is_test_path

    return is_test_path(path)


def _split_qualified(name: str):
    """'Viking._ready' -> ('Viking', '_ready'); '_ready' -> (None, '_ready')."""
    if "." in name and not is_link_name(name):
        container, _, base = name.rpartition(".")
        return container, base
    return None, name


def _qual(s: dict) -> str:
    return f"{s['container']}.{s['name']}" if s.get("container") else s["name"]


def _redact_obj(obj):
    """Redact every string field *before* serialization: JSON escaping
    (\" around a quoted secret) would otherwise hide it from the patterns."""
    if isinstance(obj, str):
        return redact(obj)
    if isinstance(obj, list):
        return [_redact_obj(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _redact_obj(v) for k, v in obj.items()}
    return obj


def _json_out(obj) -> None:
    # Fields are redacted individually; a second pass over the serialized
    # document could match across rows (e.g. a PEM header and footer).
    sys.stdout.write(json.dumps(_redact_obj(obj), indent=1) + "\n")


def _emit(args, rows: List[dict], fmt) -> None:
    if args.json:
        _json_out(rows[: args.limit])
        return
    if not rows:
        _out("(no results)")
        return
    for r in rows[: args.limit]:
        _out(fmt(r))
    if len(rows) > args.limit:
        _out(f"... {len(rows) - args.limit} more (use -n {len(rows)})")


def _no_match(args, msg: str) -> None:
    """--json: an empty JSON result on stdout, the message on stderr."""
    if args.json:
        _json_out([])
        _err(msg)
    else:
        _out(msg)


def _defs_named(ix: Index, name: str, kinds: Optional[Sequence[str]] = None) -> List[dict]:
    container, base = _split_qualified(name)
    where, params = "s.name = ?", [base]
    if container:
        where += " AND s.container = ?"
        params.append(container)
    if kinds:
        where += " AND s.kind IN (%s)" % ",".join("?" * len(kinds))
        params.extend(kinds)
    rows = ix.symbols(where, params)
    rows.sort(key=lambda s: (KIND_PRIORITY.get(s["kind"], 9), _is_test(s["file"]),
                             -s["rank"], s["file"], s["line"]))
    return rows


# ---- commands -------------------------------------------------------------

def cmd_find(ix: Index, args) -> int:
    container, pat = _split_qualified(args.name)
    esc = pat.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    if args.exact:
        where, params = "s.name = ?", [pat]
    elif any(c in pat for c in "*?["):
        where, params = "s.name GLOB ?", [pat]
    else:
        where, params = "s.name LIKE ? ESCAPE '\\'", [f"%{esc}%"]
    if container:  # Type.member
        where += " AND s.container = ?"
        params.append(container)
    if not is_link_name(pat):
        where += " AND s.kind NOT IN ('resource', 'file')"
    if args.kind:
        kinds = args.kind.split(",")
        where += " AND s.kind IN (%s)" % ",".join("?" * len(kinds))
        params.extend(kinds)
    # Filter and order in SQL so the candidate cap keeps the best matches.
    where += (" ORDER BY CASE WHEN s.name = ? THEN 0 WHEN lower(s.name) = lower(?) THEN 1"
              " WHEN s.name LIKE ? ESCAPE '\\' THEN 2 ELSE 3 END, f.rank DESC")
    params += [pat, pat, f"{esc}%"]
    rows = ix.symbols(where, params, limit=5000)
    low = pat.lower()

    def key(r):
        n = r["name"]
        match = 0 if n == pat else 1 if n.lower() == low else 2 if n.lower().startswith(low) else 3
        return (match, KIND_PRIORITY.get(r["kind"], 9), _is_test(r["file"]), -r["rank"],
                r["file"], r["line"])

    rows.sort(key=key)
    _emit(args, rows, lambda r: f"{r['file']}:{r['line']}  {r['kind']:<11} {_qual(r)}  {r['signature']}")
    return 0


def _ref_rows(ix: Index, name: str, kinds: Optional[Sequence[str]] = None,
              limit: int = 100000) -> List[dict]:
    _container, base = _split_qualified(name)
    where, params = "r.name = ?", [base]
    if kinds:
        where += " AND r.kind IN (%s)" % ",".join("?" * len(kinds))
        params.extend(kinds)
    # A use in another language is a different identifier (a GDScript `fx` is
    # not a C typedef `fx`), unless an interop bridge links them (Swift -> C).
    # Filtered in SQL so the row cap keeps in-family uses.
    fams = _def_families(ix, base)
    if fams:
        # Own-family uses, plus bridged uses (Swift -> C) of calls/types only,
        # and only toward a bridgeable definition (not a struct field).
        bridged = resolvable_families(_def_families(ix, base, BRIDGE_DEF_KINDS)) - fams
        own_clause, own_params = _lang_clause(ix, fams)
        clause, params2 = own_clause, list(own_params)
        if bridged:
            br_clause, br_params = _lang_clause(ix, bridged)
            clause = (f"({own_clause} OR ({br_clause} AND r.kind IN (%s)))"
                      % ",".join("?" * len(BRIDGE_REF_KINDS)))
            params2 += [*br_params, *BRIDGE_REF_KINDS]
        where += " AND " + clause
        params.extend(params2)
    rows = ix.refs(where, params, limit=limit)
    rows.sort(key=lambda r: (_is_test(r["file"]), -r["rank"], r["file"], r["line"]))
    return rows


def _lang_clause(ix: Index, fams: set, col: str = "f.lang"):
    """SQL condition (and params) for files whose language is in ``fams``."""
    langs_ok = [lang for (lang,) in ix.conn.execute("SELECT DISTINCT lang FROM files")
                if lang is not None and family(lang) in fams]
    parts = []
    if langs_ok:
        parts.append(f"{col} IN (%s)" % ",".join("?" * len(langs_ok)))
    if family(None) in fams:
        parts.append(f"{col} IS NULL")
    return ("(" + " OR ".join(parts) + ")" if parts else "0"), langs_ok


def _def_families(ix: Index, name: str, kinds: Optional[Sequence[str]] = None) -> set:
    sql = ("SELECT DISTINCT f.lang FROM symbols s JOIN files f ON f.id = s.file_id "
           "WHERE s.name = ?")
    params: List = [name]
    if kinds:
        sql += " AND s.kind IN (%s)" % ",".join("?" * len(kinds))
        params.extend(kinds)
    return {family(lang) for (lang,) in ix.conn.execute(sql, params)}


def _fmt_ref(r: dict) -> str:
    scope = f" in {r['scope']}" if r["scope"] else ""
    return f"{r['file']}:{r['line']}  {r['kind']:<8}{scope}  | {r['text']}"


def _note_qualifier(name: str) -> None:
    container, base = _split_qualified(name)
    if container:
        _err(f"note: qualifier '{container}.' ignored for references (receiver types are not "
             f"resolved); showing every use of {base}. Qualifiers narrow find/context/callees.")


def cmd_refs(ix: Index, args) -> int:
    kinds = args.kind.split(",") if args.kind else None
    _note_qualifier(args.name)
    rows = _ref_rows(ix, args.name, kinds)
    _emit(args, rows, _fmt_ref)
    return 0


def cmd_callers(ix: Index, args) -> int:
    _note_qualifier(args.name)
    kinds = CALL_KINDS + ("ref",)
    # A function passed as an argument (tween_callback(_finish)) is a call site.
    if _defs_named(ix, _split_qualified(args.name)[1], CALLABLE_KINDS + ("prototype",)):
        kinds += ("arg",)
    rows = _ref_rows(ix, args.name, kinds)
    _emit(args, rows, _fmt_ref)
    if not rows and not args.json:
        types = _defs_named(ix, args.name, TYPE_KINDS)
        if types:
            n = len(_ref_rows(ix, args.name))
            _out(f"({args.name} is a {types[0]['kind']}; it is used, not called: "
                 f"privrepomap refs {args.name} lists its {n} uses, impls {args.name} its subtypes)")
    return 0


def _callees_of(ix: Index, d: dict) -> List[dict]:
    calls = ix.conn.execute(
        "SELECT r.name, r.kind, MIN(r.line), COUNT(*) FROM refs r JOIN files f ON f.id=r.file_id "
        "WHERE f.path=? AND r.line BETWEEN ? AND ? AND r.scope = ? "
        "AND r.kind IN ('call','emit','connect') "
        "GROUP BY r.name, r.kind ORDER BY MIN(r.line)",
        (d["file"], d["line"], d["end_line"], _qual(d))).fetchall()
    out = []
    dfam = family(d.get("lang"))
    for name, kind, line, count in calls:
        # Which families define this name at all (uncapped), then fetch only
        # targets this caller's language can mean.
        all_fams = _def_families(ix, name)
        own = dfam in all_fams
        tfams = {f for f in all_fams if resolves(dfam, f, own)}
        if not tfams:
            out.append({"name": name, "kind": kind, "line": line, "count": count,
                        "targets": [], "ambiguous": False})
            continue
        clause, lang_params = _lang_clause(ix, tfams)
        kinds = ("function", "method", "constructor", "destructor", "signal", "class",
                 "struct", "actor", "enum", "macro", "prototype")
        if not own:  # across a bridge: only bridgeable definitions
            kinds = tuple(k for k in kinds if k in BRIDGE_DEF_KINDS)
        targets = ix.symbols("s.name = ? AND s.kind IN (%s) AND " % ",".join("?" * len(kinds))
                             + clause, [name, *kinds, *lang_params], limit=50)
        targets.sort(key=lambda s: (s["kind"] == "prototype", s["file"] != d["file"],
                                    s["container"] != d["container"],
                                    _is_test(s["file"]), -s["rank"]))
        # A header prototype next to its definition is not a second candidate.
        real = [t for t in targets if t["kind"] != "prototype"]
        out.append({"name": name, "kind": kind, "line": line, "count": count,
                    "targets": [f"{t['file']}:{t['line']}" for t in targets[:3]],
                    "ambiguous": len(real or targets) > 1})
    return out


def cmd_callees(ix: Index, args) -> int:
    defs = _defs_named(ix, args.name, CALLABLE_KINDS)
    if not defs:
        _no_match(args, f"(no function/method named {args.name})")
        return 1
    result = []
    for d in defs[:5]:
        result.append({"def": f"{d['file']}:{d['line']}", "name": _qual(d),
                       "callees": _callees_of(ix, d)})
    if args.json:
        _json_out(result)
        return 0
    for item in result:
        _out(f"== {item['name']}  ({item['def']})")
        unresolved = []
        for c in item["callees"]:
            if c["targets"]:
                more = " (+ambiguous)" if c["ambiguous"] else ""
                verb = "" if c["kind"] == "call" else f"[{c['kind']}] "
                _out(f"  {verb}{c['name']}  -> {c['targets'][0]}{more}")
            else:
                unresolved.append(c["name"])
        if unresolved:
            _out(f"  (external/builtin: {', '.join(unresolved)})")
    return 0


def _impls(ix: Index, name: str, depth: int) -> List[dict]:
    out, frontier, seen = [], [name], {name}
    for level in range(1, depth + 1):
        nxt = []
        for n in frontier:
            for r in _ref_rows(ix, n, ("inherits",)):
                sub = r["scope"] or Path(r["file"]).stem
                out.append({"file": r["file"], "line": r["line"], "type": sub, "base": n,
                            "depth": level, "text": r["text"]})
                base = sub.rpartition(".")[2]
                if base not in seen:
                    seen.add(base)
                    nxt.append(base)
            for s in ix.symbols("s.name = ? AND s.kind = 'extension'", [n]):
                out.append({"file": s["file"], "line": s["line"], "type": f"extension {n}",
                            "base": n, "depth": level, "text": s["signature"]})
        frontier = nxt
        if not frontier:
            break
    return out


def cmd_impls(ix: Index, args) -> int:
    rows = _impls(ix, args.name, args.depth)
    _emit(args, rows, lambda r: f"{'  ' * (r['depth'] - 1)}{r['file']}:{r['line']}  {r['type']}"
                                f"  ({r['base']})  | {r['text']}")
    return 0


def _resolve_file(ix: Index, path: str) -> Optional[str]:
    p = Path(path)
    cands = [p] if p.is_absolute() else [Path.cwd() / p, ix.root / p]
    for c in cands:
        rel = ix.rel(str(c))
        if ix.conn.execute("SELECT 1 FROM files WHERE path=?", (rel,)).fetchone():
            return rel
    hits = [r for (r,) in ix.conn.execute("SELECT path FROM files WHERE path LIKE ?", (f"%{path}",))]
    return hits[0] if len(hits) == 1 else None


def cmd_outline(ix: Index, args) -> int:
    rel = _resolve_file(ix, args.file)
    if rel is None:
        if args.json:
            _json_out([])
        _err(f"not an indexed file: {args.file}")
        return 1
    rows = ix.symbols("f.path = ? AND s.kind NOT IN ('resource', 'file') ORDER BY s.line",
                      [rel], limit=5000)
    if not args.json:
        _out(f"{rel}")
    _emit(args, rows, lambda r: f"{r['line']:>5}  {'  ' if r['container'] else ''}"
                                f"{r['kind']:<11} {r['name']}  {r['signature']}")
    return 0


def cmd_context(ix: Index, args) -> int:
    from .filescan import read_text

    defs = _defs_named(ix, args.name)
    defs = [d for d in defs if d["kind"] not in LINK_KINDS]
    if not defs:
        _no_match(args, f"(no definition named {args.name}; try: privrepomap find {args.name})")
        return 1
    result = []
    for d in defs[: args.defs]:
        # Redact the whole file before slicing: a cut-off PEM block would no
        # longer match. Line counts are preserved so numbering stays right.
        code = redact_keep_lines(read_text(str(ix.root / d["file"])) or "")
        lines = code.splitlines()
        end = min(d["end_line"], d["line"] + args.lines - 1)
        body = lines[d["line"] - 1: end]
        item = {"def": f"{d['file']}:{d['line']}-{d['end_line']}", "kind": d["kind"],
                "start": d["line"], "name": _qual(d), "source": redact("\n".join(body)),
                "truncated": d["end_line"] > end}
        cal = _ref_rows(ix, d["name"], CALL_KINDS)
        item["callers"] = [f"{r['file']}:{r['line']} in {r['scope'] or '?'}" for r in cal[:12]]
        item["callers_total"] = len(cal)
        if d["kind"] in CALLABLE_KINDS:
            item["callees"] = [c["name"] + (f" -> {c['targets'][0]}" if c["targets"] else "")
                               for c in _callees_of(ix, d)]
        if d["kind"] in TYPE_KINDS:
            item["impls"] = [f"{r['file']}:{r['line']} {r['type']}" for r in _impls(ix, d["name"], 2)]
            item["members"] = [f"{s['line']} {s['kind']} {s['name']}" for s in ix.symbols(
                "s.container = ? AND f.path = ? ORDER BY s.line", [d["name"], d["file"]], limit=60)]
        result.append(item)
    if args.json:
        _json_out(result)
        return 0
    for it in result:
        _out(f"== {it['kind']} {it['name']}  {it['def']}")
        for i, ln in enumerate(it["source"].splitlines()):
            _out(f"{it['start'] + i:>5}| {ln}")
        if it["truncated"]:
            _out("     | ... (truncated; --lines N for more)")
        if it.get("members"):
            _out(f"-- members ({len(it['members'])}): " + "; ".join(it["members"][:40]))
        if it.get("impls"):
            _out(f"-- subtypes/extensions ({len(it['impls'])}):")
            for x in it["impls"][:15]:
                _out(f"   {x}")
        _out(f"-- callers ({it['callers_total']}):")
        for x in it["callers"]:
            _out(f"   {x}")
        if it.get("callees") is not None:
            _out("-- callees: " + (", ".join(it["callees"]) if it["callees"] else "(none)"))
        _out()
    return 0


def cmd_impact(ix: Index, args) -> int:
    rel = _resolve_file(ix, args.target)
    if rel is not None:
        name_kinds: Dict[str, set] = {}
        for n, k in ix.conn.execute(
                "SELECT DISTINCT s.name, s.kind FROM symbols s JOIN files f ON f.id=s.file_id "
                "WHERE f.path=?", (rel,)):
            name_kinds.setdefault(n, set()).add(k)
        names = list(name_kinds)
        exclude = rel
        (groot, tlang) = ix.conn.execute(
            "SELECT godot_root, lang FROM files WHERE path=?", (rel,)).fetchone()
        target_fam = family(tlang)
        same_project = {p for (p,) in ix.conn.execute(
            "SELECT path FROM files WHERE godot_root IS ?", (groot,))}
    else:
        names = [_split_qualified(args.target)[1]]
        name_kinds = {}
        exclude = None
        same_project = None
        target_fam = None
    # Names defined in many files ("_ready", "update") say nothing about this
    # file specifically; keep the distinctive ones (and res:// paths).
    # Counted within the target's language family, and never for path links
    # (res://, include:), which name one file however common the basename.
    specific = []
    fam_clause, fam_params = (_lang_clause(ix, {target_fam}) if target_fam is not None
                              else ("1", []))
    for n in names:
        if is_link_name(n):
            specific.append(n)
            continue
        (cnt,) = ix.conn.execute(
            "SELECT COUNT(DISTINCT s.file_id) FROM symbols s JOIN files f ON f.id = s.file_id "
            "WHERE s.name=? AND " + fam_clause, (n, *fam_params)).fetchone()
        if cnt <= args.max_defs:
            specific.append(n)
    hits: Dict[str, dict] = {}
    for n in specific:
        name_fams = _def_families(ix, n) if target_fam is not None else set()
        for r in _ref_rows(ix, n):
            if r["file"] == exclude:
                continue
            # Only uses that can mean *this* file's definition (same language
            # family, or an interop bridge with no same-family definition).
            if target_fam is not None:
                rfam = family(r["lang"])
                if not resolves(rfam, target_fam, rfam in name_fams):
                    continue
                if rfam != target_fam and not (
                        r["kind"] in BRIDGE_REF_KINDS
                        and name_kinds.get(n, set()) & set(BRIDGE_DEF_KINDS)):
                    continue  # bridged use of a non-bridgeable name (a field)
            # res:// paths are per Godot project: same path in another project is another file.
            if n.startswith("res://") and same_project is not None and r["file"] not in same_project:
                continue
            h = hits.setdefault(r["file"], {"file": r["file"], "refs": 0, "names": set(),
                                            "rank": r["rank"]})
            h["refs"] += 1
            h["names"].add(n)
    rows = sorted(hits.values(), key=lambda h: (-len(h["names"]), -h["refs"], -h["rank"]))
    for h in rows:
        h["names"] = sorted(h["names"])
    _emit(args, rows, lambda h: f"{h['file']}  ({h['refs']} refs via {', '.join(h['names'][:6])}"
                                f"{'...' if len(h['names']) > 6 else ''})")
    return 0


def cmd_index(ix: Index, args) -> int:
    if args.json:
        _json_out({**ix.stats(), "refresh": ix.last_refresh})
        return 0
    if not args.quiet:
        s = ix.stats()
        langs = ", ".join(f"{k} {v}" for k, v in s["languages"].items())
        _out(f"{s['root']}: {s['files']} files ({langs}), {s['symbols']} symbols, "
             f"{s['refs']} refs  [{ix.last_refresh.get('parsed', 0)} parsed in "
             f"{ix.last_refresh.get('ms', 0)} ms]")
    return 0


def cmd_stats(ix: Index, args) -> int:
    _json_out(ix.stats())
    return 0


def cmd_map(ix: Index, args) -> int:
    from .filescan import read_text
    from .repomap import RepoMap, Tag
    from .tokenizer import count_tokens

    tags = ix.all_tags()
    root = str(ix.root)

    def provider(fname: str, rel_fname: str):
        return [Tag(rel_fname, fname, line, name, kind)
                for line, name, kind in tags.get(rel_fname, ())]

    rm = RepoMap(map_tokens=args.map_tokens, root=root,
                 token_counter_func=lambda t: count_tokens(t, strategy="heuristic"),
                 file_reader_func=read_text,
                 output_handler_funcs={"info": _err, "warning": _err, "error": _err},
                 tags_provider=provider)
    chat = [str((Path.cwd() / f).resolve()) for f in (args.chat_files or [])]
    others = [os.path.join(root, p) for p, _rank in ix.files()]
    content, _report = rm.get_repo_map(
        chat_files=chat, other_files=[o for o in others if o not in set(chat)],
        mentioned_idents=set(args.mentioned_idents or []) or None)
    if args.json:
        _json_out({"map": content or ""})
    else:
        _out(content or "No repository map generated.")
    return 0


# ---- argument parsing -------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", help="repository root (default: nearest .privrepomap/ or .git)")
    common.add_argument("--json", action="store_true", help="machine-readable output")
    common.add_argument("-n", "--limit", type=int, default=50, help="max rows (default 50)")
    common.add_argument("--no-refresh", action="store_true",
                        help="skip the freshness check (use the index as-is)")
    common.add_argument("-v", "--verbose", action="store_true", help="timings on stderr")

    p = argparse.ArgumentParser(prog="privrepomap", description="Offline code navigation.")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("find", parents=[common], help="find definitions")
    s.add_argument("name")
    s.add_argument("--exact", action="store_true")
    s.add_argument("--kind", help="comma list, e.g. class,struct,protocol")
    s = sub.add_parser("refs", parents=[common], help="all references to a name")
    s.add_argument("name")
    s.add_argument("--kind", help="comma list: call,type,member,inherits,emit,connect,load,import,arg")
    s = sub.add_parser("callers", parents=[common], help="call/emit/connect sites")
    s.add_argument("name")
    s = sub.add_parser("callees", parents=[common], help="what a function calls")
    s.add_argument("name")
    s = sub.add_parser("impls", parents=[common], help="subtypes / conformers / extensions")
    s.add_argument("name")
    s.add_argument("--depth", type=int, default=3)
    s = sub.add_parser("outline", parents=[common], help="definitions in a file")
    s.add_argument("file")
    s = sub.add_parser("context", parents=[common], help="source + callers + callees")
    s.add_argument("name")
    s.add_argument("--lines", type=int, default=80, help="max source lines per definition")
    s.add_argument("--defs", type=int, default=3, help="max definitions shown")
    s = sub.add_parser("impact", parents=[common], help="files affected by a file/symbol")
    s.add_argument("target")
    s.add_argument("--max-defs", type=int, default=3,
                   help="ignore names defined in more than N files (default 3)")
    s = sub.add_parser("index", parents=[common], help="build/refresh the index")
    s.add_argument("--rebuild", action="store_true")
    s.add_argument("-q", "--quiet", action="store_true")
    sub.add_parser("stats", parents=[common], help="index statistics (JSON)")
    s = sub.add_parser("map", parents=[common], help="token-budgeted PageRank map")
    s.add_argument("--map-tokens", type=int, default=4096)
    s.add_argument("--chat-files", nargs="*")
    s.add_argument("--mentioned-idents", nargs="*")
    return p


HANDLERS = {
    "find": cmd_find, "refs": cmd_refs, "callers": cmd_callers, "callees": cmd_callees,
    "impls": cmd_impls, "outline": cmd_outline, "context": cmd_context,
    "impact": cmd_impact, "index": cmd_index, "stats": cmd_stats, "map": cmd_map,
}


def main(argv: Optional[List[str]] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "hook":
        from .claude import hook_main

        return hook_main(argv[1:])
    if argv and argv[0] == "claude-install":
        from .claude import install_main

        return install_main(argv[1:])
    if argv and argv[0] == "setup":
        from .setupcmd import main as setup_main

        return setup_main(argv[1:])
    args = build_parser().parse_args(argv)
    t0 = time.perf_counter()
    # An explicit --root is used as given; otherwise search upward from cwd.
    root = Path(args.root).resolve() if args.root else find_root()
    try:
        ix = Index(str(root))
    except RuntimeError as exc:
        _err(str(exc))
        return 2
    try:
        if args.cmd == "index":
            ix.refresh(full=True, rebuild=args.rebuild)
        elif not args.no_refresh:
            empty = ix.conn.execute("SELECT 1 FROM files LIMIT 1").fetchone() is None
            if empty:
                _err(f"building index for {root} (first run)...")
            ix.refresh()
        missing = ix.missing_grammars()
        # Warn once per set of missing grammars, not on every query.
        if args.cmd in ("index", "stats") or ix.note_missing_grammars(missing):
            for lang in missing:
                _err(missing_grammar_message(lang))
        rc = HANDLERS[args.cmd](ix, args)
    except BrokenPipeError:
        rc = 0
    finally:
        ix.close()
    if args.verbose:
        _err(f"{args.cmd}: {ix.last_refresh} total {(time.perf_counter() - t0) * 1000:.1f} ms")
    return rc

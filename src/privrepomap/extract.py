"""Symbol / reference extraction for the persistent index.

Parses one file with the pure tree_sitter Parser + Query API (grammars loaded
cache-only via privrepomap.grammars) and returns rows richer than the map's
Tag: each definition carries its kind (struct, protocol, signal, ...), line
span, container and one-line signature; each reference carries its kind
(call, type, inherits, emit, connect, ...), the enclosing definition (its
scope, which is what makes "callers" work) and the source line.

Kept separate from repomap.py so the index never imports networkx or
grep_ast's renderer. No network access.
"""

from __future__ import annotations

from typing import Dict, List, NamedTuple, Optional, Tuple

from . import godot
from .grammars import GrammarNotInstalled, load_language
from .scm import get_scm_fname

# Bump when extraction output changes; stale index rows are then rebuilt.
EXTRACTOR_VERSION = 4


class Sym(NamedTuple):
    name: str
    kind: str
    line: int
    end_line: int
    container: str
    signature: str


class Ref(NamedTuple):
    name: str
    kind: str
    line: int
    scope: str
    text: str


def lang_for(path: str) -> Optional[str]:
    from grep_ast import filename_to_lang

    try:
        return filename_to_lang(path)
    except Exception:
        return None


def indexable_suffixes() -> Tuple[str, ...]:
    """File suffixes whose language has a bundled tags query (+ Godot scenes)."""
    from grep_ast.parsers import PARSERS

    sufs = {ext.lower() for ext, lang in PARSERS.items() if get_scm_fname(lang)}
    return tuple(sorted(sufs | set(godot.RESOURCE_SUFFIXES)))


# Syntax nodes that *are* a definition (the name node's ancestor we take the
# span/signature from). Language-agnostic: node type names rarely collide.
DEF_NODE_TYPES = {
    # swift
    "class_declaration", "protocol_declaration", "function_declaration",
    "protocol_function_declaration", "init_declaration", "deinit_declaration",
    "subscript_declaration", "property_declaration", "typealias_declaration",
    "enum_entry", "protocol_property_declaration",
    # gdscript
    "class_name_statement", "class_definition", "function_definition",
    "constructor_definition", "signal_statement", "const_statement",
    "enum_definition", "enumerator", "variable_statement",
    # python
    "decorated_definition", "assignment",
    # javascript / typescript
    "method_definition", "class", "function_expression",
    "generator_function", "generator_function_declaration", "variable_declarator",
    "pair", "assignment_expression", "interface_declaration",
    "type_alias_declaration", "enum_declaration", "abstract_class_declaration",
}

# Definition kinds that can enclose code (scopes for refs / containers for defs).
SCOPE_KINDS = {
    "class", "struct", "enum", "actor", "extension", "protocol", "interface",
    "function", "method", "constructor", "module",
}
TYPE_KINDS = {"class", "struct", "enum", "actor", "extension", "protocol", "interface"}

# A Swift var/let inside one of these is a local, not a property.
_LOCAL_SCOPES = {
    "function_body", "lambda_literal", "computed_property", "computed_getter",
    "computed_setter", "willset_didset_block", "statements", "if_statement",
    "guard_statement", "for_statement", "while_statement",
}

_SWIFT_DECL_KEYWORDS = {"class", "struct", "enum", "actor", "extension"}

# When one syntax node is captured as several ref kinds, keep the most specific.
_REF_PRIORITY = {
    "inherits": 0, "emit": 1, "connect": 2, "call": 3, "import": 4,
    "type": 5, "load": 6, "member": 7, "arg": 8,
}

_REF_KIND_ALIASES = {"class": "type", "implementation": "inherits"}

_PARSER_QUERY_CACHE: Dict[str, tuple] = {}
_WARNED: set = set()


def _warn_once(key: str, msg: str) -> None:
    if key not in _WARNED:
        _WARNED.add(key)
        import sys

        sys.stderr.write(f"privrepomap: {msg}\n")


def _parser_and_query(lang: str):
    cached = _PARSER_QUERY_CACHE.get(lang)
    if cached is not None:
        return cached
    from tree_sitter import Parser, Query

    from .filescan import read_text

    scm = get_scm_fname(lang)
    text = read_text(scm, silent=True) if scm else None
    if not text:
        _PARSER_QUERY_CACHE[lang] = (None, None)
        return None, None
    language = load_language(lang)  # may raise GrammarNotInstalled
    pq = (Parser(language), Query(language, text))
    _PARSER_QUERY_CACHE[lang] = pq
    return pq


def _txt(node) -> str:
    return node.text.decode("utf-8", "replace") if node is not None and node.text else ""


def _def_node(name_node):
    """Nearest ancestor (within a few levels) that is a definition node."""
    cur = name_node.parent
    for _ in range(4):
        if cur is None:
            break
        if cur.type in DEF_NODE_TYPES:
            return cur
        cur = cur.parent
    return name_node.parent or name_node


def _has_local_ancestor(node) -> bool:
    cur = node.parent
    while cur is not None:
        if cur.type in _LOCAL_SCOPES:
            return True
        if cur.type in ("class_body", "protocol_body", "enum_class_body", "source_file"):
            return False
        cur = cur.parent
    return False


def _swift_decl_kind(node) -> Optional[str]:
    for child in node.children:
        if not child.is_named and child.type in _SWIFT_DECL_KEYWORDS:
            return child.type
    return None


def _signature(def_node, lines: List[str]) -> str:
    row = def_node.start_point[0]
    if row >= len(lines):
        return ""
    sig = lines[row].strip()
    if sig.endswith("{"):
        sig = sig[:-1].rstrip()
    return sig[:200]


def extract(fname: str, rel_fname: str, code: str, lang: Optional[str]
            ) -> Tuple[List[Sym], List[Ref], bool]:
    """Return (symbols, refs, complete) for one file.

    complete is False when the grammar is not installed locally, so the index
    retries the file later instead of caching an empty result.
    """
    syms: List[Sym] = []
    refs: List[Ref] = []
    complete = True
    lines = code.splitlines()

    if lang:
        try:
            parser, query = _parser_and_query(lang)
        except GrammarNotInstalled:
            parser = query = None
            complete = False
        except Exception as exc:  # e.g. a query incompatible with the grammar
            _warn_once(lang, f"skipping {lang} tags: {exc}")
            parser = query = None
        if parser is not None and query is not None:
            try:
                s, r = _tree_sitter(lang, code, lines, parser, query)
                syms.extend(s)
                refs.extend(r)
            except Exception as exc:  # one bad file must not abort the refresh
                _warn_once(f"{lang}:{rel_fname}", f"skipping {rel_fname}: {exc}")

    if godot.is_godot_file(fname):
        syms_g, refs_g = _godot(fname, rel_fname, code, lines)
        syms.extend(syms_g)
        refs.extend(refs_g)
    return syms, refs, complete


def _tree_sitter(lang, code, lines, parser, query):
    from tree_sitter import QueryCursor

    tree = parser.parse(code.encode("utf-8"))
    captures = QueryCursor(query).captures(tree.root_node)

    # GDScript: the script itself is a class; top-level members belong to it.
    file_class = ""
    if lang == "gdscript":
        for child in tree.root_node.named_children:
            if child.type == "class_name_statement":
                file_class = _txt(child.named_children[0]) if child.named_children else ""
                break

    # ---- definitions ---------------------------------------------------
    pending: List[tuple] = []  # (def_node, name, kind)
    seen_names: set = set()

    for cap, nodes in captures.items():
        if cap.startswith("name.definition."):
            kind = cap.split(".", 2)[2]
            for n in nodes:
                key = (n.start_byte, n.end_byte)
                if key in seen_names:
                    continue
                seen_names.add(key)
                dn = _def_node(n)
                k = kind
                if lang == "swift":
                    if dn.type == "class_declaration":
                        k = "extension" if kind == "extension" else (_swift_decl_kind(dn) or kind)
                    elif kind == "property" and _has_local_ancestor(dn):
                        continue
                    elif dn.type == "protocol_declaration":
                        k = "protocol"
                    elif dn.type == "enum_entry":
                        k = "case"
                    elif dn.type == "typealias_declaration":
                        k = "typealias"
                    elif dn.type in ("init_declaration", "deinit_declaration"):
                        k = "constructor"
                pending.append((dn, _txt(n), k))
        elif cap == "definition.function" and lang == "gdscript":
            for n in nodes:
                if n.type == "constructor_definition":
                    pending.append((n, "_init", "constructor"))

    # Containers need every def node known first.
    def_kind_by_id = {dn.id: (name, k) for dn, name, k in pending}

    def _container(node) -> str:
        cur = node.parent
        while cur is not None:
            hit = def_kind_by_id.get(cur.id)
            if hit and hit[1] in TYPE_KINDS:
                return hit[0]
            cur = cur.parent
        return file_class

    defs: Dict[int, Tuple[str, str]] = {}  # def node id -> (qualified name, kind)
    syms: List[Sym] = []
    for dn, name, k in pending:
        if lang == "gdscript" and dn.type == "class_name_statement":
            end_line = len(lines) or 1
            container = ""
        else:
            end_line = dn.end_point[0] + 1
            container = "" if (name == file_class and k == "class") else _container(dn)
        if k == "function" and container:
            k = "method"
        if lang == "gdscript" and name == "_init" and k in ("function", "method"):
            k = "constructor"  # inner-class _init parses as a plain function_definition
        syms.append(Sym(name, k, dn.start_point[0] + 1, end_line, container,
                        _signature(dn, lines)))
        if k in SCOPE_KINDS:
            defs[dn.id] = (f"{container}.{name}" if container else name, k)

    def _scope(node) -> str:
        cur = node.parent
        while cur is not None:
            hit = defs.get(cur.id)
            if hit:
                return hit[0]
            cur = cur.parent
        return file_class

    # ---- references ----------------------------------------------------
    best: Dict[Tuple[int, int], tuple] = {}
    extra: List[Ref] = []
    for cap, nodes in captures.items():
        if not cap.startswith("name.reference."):
            continue
        kind = cap.split(".", 2)[2]
        kind = _REF_KIND_ALIASES.get(kind, kind)
        for n in nodes:
            k = kind
            if lang == "gdscript":
                k = _gdscript_ref_kind(n, k, extra, lines, _scope)
            elif lang == "swift" and k == "call" and n.parent is not None \
                    and n.parent.type == "navigation_suffix":
                nav = n.parent.parent
                if not (nav is not None and nav.parent is not None
                        and nav.parent.type == "call_expression"
                        and nav.parent.named_children
                        and nav.parent.named_children[0].id == nav.id):
                    k = "member"
            key = (n.start_byte, n.end_byte)
            prev = best.get(key)
            if prev is None or _REF_PRIORITY.get(k, 9) < _REF_PRIORITY.get(prev[0], 9):
                best[key] = (k, n)

    refs: List[Ref] = []
    for key, (k, n) in best.items():
        if key in seen_names:
            continue  # a definition's own name is not a reference to it
        row = n.start_point[0]
        text = lines[row].strip()[:200] if row < len(lines) else ""
        refs.append(Ref(_txt(n), k, row + 1, _scope(n), text))
    refs.extend(extra)
    return syms, refs


_GD_EMIT = {"emit"}
_GD_CONNECT = {"connect", "disconnect", "is_connected"}


def _gdscript_ref_kind(n, kind, extra, lines, scope_fn) -> str:
    """Refine GDScript refs into signal emit / connect edges."""
    parent = n.parent
    if parent is None:
        return kind
    # sig.emit(...) / sig.connect(cb): the signal identifier in an attribute chain.
    if parent.type == "attribute":
        nxt = n.next_named_sibling
        if nxt is not None and nxt.type == "attribute_call" and nxt.named_children:
            method = _txt(nxt.named_children[0])
            if method in _GD_EMIT:
                return "emit"
            if method in _GD_CONNECT:
                return "connect"
            if method == "new":
                return "call"  # Foo.new(): instantiation counts as a call of Foo
    # x.connect(_on_cb): the callback passed to connect(). Any other bare
    # identifier argument is a value (or a callback), not a call.
    if parent.type == "arguments":
        owner = parent.parent
        if owner is not None and owner.type == "attribute_call" and owner.named_children \
                and _txt(owner.named_children[0]) in _GD_CONNECT:
            return "connect"
        return "arg"
    # emit_signal("name", ...) / connect("name", ...): string signal names.
    if parent.type == "call" and _txt(n) in ("emit_signal", "connect") \
            and parent.named_children and parent.named_children[0].id == n.id:
        args = n.next_named_sibling
        if args is not None and args.named_children and args.named_children[0].type == "string":
            sig = _txt(args.named_children[0]).strip("\"'&^")
            if sig.isidentifier():
                row = n.start_point[0]
                extra.append(Ref(sig, "emit" if _txt(n) == "emit_signal" else "connect",
                                 row + 1, scope_fn(n), lines[row].strip()[:200]))
    return kind


def _godot(fname, rel_fname, code, lines):
    syms: List[Sym] = []
    refs: List[Ref] = []
    is_scene = fname.endswith(godot.RESOURCE_SUFFIXES)
    for line, name, kind in godot.extract_tags(fname, code):
        text = lines[line - 1].strip()[:200] if 0 < line <= len(lines) else ""
        if kind == "def":
            if godot.is_link_name(name):
                syms.append(Sym(name, "resource", 1, len(lines) or 1, "", name))
            else:
                syms.append(Sym(name, "autoload", line, line, "", text))
        else:
            if godot.is_link_name(name):
                rk = "load"
            else:
                rk = "connect" if is_scene else "ref"
            refs.append(Ref(name, rk, line, rel_fname if is_scene else "", text))
    return syms, refs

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

import os
import threading
from typing import Dict, List, NamedTuple, Optional, Tuple

from . import godot, langs
from .grammars import GrammarNotInstalled, load_language
from .scm import get_scm_fname

# Bump when extraction output changes; stale index rows are then rebuilt.
EXTRACTOR_VERSION = 9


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


def lang_for(path: str, code: Optional[str] = None) -> Optional[str]:
    """tree-sitter language for path (code lets a .h header be sniffed as C or C++)."""
    return langs.detect_lang(path, code)


def indexable_suffixes() -> Tuple[str, ...]:
    """File suffixes whose language has a bundled tags query (+ Godot scenes)."""
    from grep_ast.parsers import PARSERS

    sufs = {ext.lower() for ext, lang in PARSERS.items() if get_scm_fname(lang)}
    sufs |= {ext for ext, lang in langs.EXT_LANGS.items() if get_scm_fname(lang)}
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
    "function", "method", "constructor", "destructor", "module", "namespace",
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
    "type": 5, "load": 6, "member": 7, "arg": 8, "read": 9,
}

_REF_KIND_ALIASES = {"class": "type", "implementation": "inherits"}

_PARSER_QUERY_CACHE: Dict[str, tuple] = {}
_PARSE_LOCK = threading.Lock()
_WARNED: set = set()


def _warn_once(key: str, msg: str) -> None:
    if key not in _WARNED:
        _WARNED.add(key)
        import sys

        sys.stderr.write(f"privrepomap: {msg}\n")


def _scm_identity(scm: Optional[str]):
    if not scm:
        return None
    try:
        st = os.stat(scm)
    except OSError:
        return None
    return (scm, st.st_size, st.st_mtime_ns)


def _parser_and_query(lang: str):
    """Compiled (Parser, Query) for lang, recompiled when its .scm changes."""
    scm = get_scm_fname(lang)
    ident = _scm_identity(scm)
    cached = _PARSER_QUERY_CACHE.get(lang)
    if cached is not None and cached[0] == ident:
        return cached[1]
    from tree_sitter import Parser, Query

    from .filescan import read_text

    text = read_text(scm, silent=True) if scm else None
    if not text:
        _PARSER_QUERY_CACHE[lang] = (ident, (None, None))
        return None, None
    language = load_language(lang)  # may raise GrammarNotInstalled
    pq = (Parser(language), Query(language, text))
    _PARSER_QUERY_CACHE[lang] = (ident, pq)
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


def _is_last_type_id(node) -> bool:
    """For Outer.Inner (a user_type with several type_identifiers): is node Inner?"""
    parent = node.parent
    if parent is None or parent.type != "user_type":
        return True
    ids = [c for c in parent.named_children if c.type == "type_identifier"]
    return not ids or ids[-1].id == node.id


def _swift_decl_kind(node) -> Optional[str]:
    for child in node.children:
        if not child.is_named and child.type in _SWIFT_DECL_KEYWORDS:
            return child.type
    return None


C_LANGS = {"c", "cpp"}

# Declarator wrappers between a C/C++ name and the node that declares it.
_C_DECLARATORS = {
    "function_declarator", "pointer_declarator", "reference_declarator",
    "parenthesized_declarator", "init_declarator", "array_declarator",
    "qualified_identifier", "destructor_name", "attributed_declarator",
}
# A declaration under one of these is a local, not a file/namespace-scope one.
_C_LOCAL_SCOPES = {
    "compound_statement", "parameter_list", "for_statement", "for_range_loop",
    "condition_clause", "catch_clause", "lambda_expression", "template_parameter_list",
    "function_definition",  # K&R parameter declarations: int f(a) int a; {...}
}
# The declaring node each refined kind must sit under (anything else is a
# parameter, a cast, a K&R parameter, ...).
_C_DECLARING = {
    "variable": ("declaration",),
    "property": ("field_declaration",),
    "typealias": ("type_definition",),
}
_C_TAGGED = ("struct_specifier", "union_specifier", "enum_specifier", "class_specifier")


def _c_scope_name(node) -> str:
    if node is None:
        return ""
    if node.type == "template_type":
        return _txt(node.child_by_field_name("name"))
    return _txt(node)


def _c_is_local(dn) -> bool:
    cur = dn.parent
    while cur is not None:
        if cur.type in _C_LOCAL_SCOPES:
            return True
        cur = cur.parent
    return False


def _c_refine(n, kind):
    """(def_node, name, kind, explicit_container) for a C/C++ name, or None to skip.

    Walks out of the declarator wrappers to the declaring node: a function
    name under a declaration without a body is a prototype; A::m / A::~A carry
    their class as an explicit container; locals are dropped.
    """
    name = _txt(n)
    scope = ""
    dtor = False
    cur = n.parent
    while cur is not None and cur.type in _C_DECLARATORS:
        if cur.type == "destructor_name":
            dtor = True
        elif cur.type == "qualified_identifier" and not scope:
            scope = _c_scope_name(cur.child_by_field_name("scope"))
        cur = cur.parent
    dn = cur if cur is not None else n
    k = kind
    if kind == "function":
        if dtor:
            name = "~" + name
        if dn.type == "function_definition":
            k = "destructor" if dtor else "function"
        elif dn.type in ("declaration", "field_declaration"):
            if _c_is_local(dn):
                return None  # Rect r(w, h); or a block-scope prototype
            k = "prototype"
        elif dn.type == "type_definition":
            k = "typealias"  # typedef int handler(void);
        else:
            return None  # friend declarations, parameters, ...
    elif kind in _C_DECLARING:
        if dn.type not in _C_DECLARING[kind]:
            return None
        if kind == "variable" and _c_is_local(dn):
            return None
    elif kind == "namespace" and n.type == "nested_namespace_specifier":
        # namespace A::B { ... }: B inside A, like the nested form.
        parts = [_txt(c) for c in n.named_children]
        name, scope = parts[-1], ".".join(parts[:-1])
    elif kind == "macro" and dn.type == "preproc_def" \
            and dn.child_by_field_name("value") is None:
        guard = dn.parent
        if guard is not None and guard.type == "preproc_ifdef" \
                and _txt(guard.child_by_field_name("name")) == name:
            return None  # include guard
    return dn, name, k, scope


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

    if lang in C_LANGS:
        for line, name, kind in langs.include_tags(rel_fname, code):
            if kind == "def":
                syms.append(Sym(name, "file", 1, len(lines) or 1, "", rel_fname))
            else:
                text = lines[line - 1].strip()[:200] if 0 < line <= len(lines) else ""
                refs.append(Ref(name, "import", line, "", text))

    if godot.is_godot_file(fname):
        syms_g, refs_g = _godot(fname, rel_fname, code, lines)
        syms.extend(syms_g)
        refs.extend(refs_g)
    return syms, refs, complete


def _tree_sitter(lang, code, lines, parser, query):
    from tree_sitter import QueryCursor

    # One Parser per language is shared; the MCP server runs map work in
    # worker threads, so parse under a lock.
    with _PARSE_LOCK:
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
    c_lang = lang in C_LANGS
    c_scope: Dict[int, str] = {}  # def node id -> explicit A:: container (C++)

    for cap, nodes in captures.items():
        if cap.startswith("name.definition."):
            kind = cap.split(".", 2)[2]
            for n in nodes:
                key = (n.start_byte, n.end_byte)
                if key in seen_names:
                    continue
                seen_names.add(key)
                if c_lang:
                    refined = _c_refine(n, kind)
                    if refined is None:
                        continue
                    dn, cname, k, cscope = refined
                    if cscope:
                        c_scope[dn.id] = cscope
                    pending.append((dn, cname, k))
                    continue
                dn = _def_node(n)
                k = kind
                if lang == "swift" and kind == "extension" and not _is_last_type_id(n):
                    continue  # extension Outer.Inner extends Inner, not Outer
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

    # JS: const run = function worker() {...}: the binding is the callable;
    # the inner name is only visible inside the body. Keep one def (the binding)
    # so calls in the body get it as their scope.
    binding_ids = {dn.id for dn, _n, _k in pending}
    pending = [(dn, name, k) for dn, name, k in pending
               if not (dn.type in ("function_expression", "generator_function")
                       and dn.parent is not None and dn.parent.id in binding_ids)]

    # Process outer definitions first so each def knows its lexical owner.
    pending.sort(key=lambda p: (p[0].start_byte, -p[0].end_byte))
    info: Dict[int, Tuple[str, str]] = {}  # def node id -> (qualified name, kind)

    # C: typedef struct { int a; } Pair;  the typedef names the anonymous
    # struct, so it is the container of its fields / enum values.
    anon_typedefs = set()
    if c_lang:
        for dn, _name, k in pending:
            if k == "typealias" and dn.type == "type_definition":
                t = dn.child_by_field_name("type")
                if t is not None and t.type in _C_TAGGED \
                        and t.child_by_field_name("name") is None \
                        and t.child_by_field_name("body") is not None:
                    anon_typedefs.add(dn.id)

    def _owner(node):
        cur = node.parent
        while cur is not None:
            hit = info.get(cur.id)
            if hit and c_lang and cur.id in anon_typedefs:
                return (hit[0], "struct")
            # C/C++: typedef/variable wrappers (typedef struct P {...} P;) own nothing.
            if hit and (not c_lang or hit[1] in SCOPE_KINDS):
                return hit
            cur = cur.parent
        return None

    namespaces = {name for _dn, name, k in pending if k == "namespace"}

    defs: Dict[int, Tuple[str, str]] = {}  # scope-capable def node id -> (qualified, kind)
    syms: List[Sym] = []
    for dn, name, k in pending:
        if lang == "gdscript" and dn.type == "class_name_statement":
            end_line = len(lines) or 1
            container = ""
            owner_kind = None
        else:
            end_line = dn.end_point[0] + 1
            if c_lang and dn.end_point[1] == 0 and dn.end_point[0] > dn.start_point[0]:
                end_line -= 1  # preprocessor nodes end after their newline
            owner = _owner(dn)
            if owner is None:
                container = "" if (name == file_class and k == "class") else file_class
                owner_kind = "class" if container else None
            else:
                # A type owner contributes its own name; a callable owner its
                # qualified name (lexical nesting: A.m.inner).
                container = owner[0].rpartition(".")[2] if owner[1] in TYPE_KINDS else owner[0]
                owner_kind = owner[1]
        if c_lang and dn.id in c_scope:  # out-of-line A::m
            if k == "namespace":
                # nested specifier inside an enclosing namespace: outer.A.B
                container = f"{container}.{c_scope[dn.id]}" if container else c_scope[dn.id]
                owner_kind = "namespace"
            else:
                container = c_scope[dn.id]
                owner_kind = "namespace" if container in namespaces else "class"
        if k == "function" and owner_kind in TYPE_KINDS:
            k = "method"
        if c_lang and k in ("function", "method") and owner_kind in TYPE_KINDS \
                and name == container.rpartition(".")[2]:
            k = "constructor"
        if lang == "gdscript" and name == "_init" and k in ("function", "method"):
            k = "constructor"  # inner-class _init parses as a plain function_definition
        syms.append(Sym(name, k, dn.start_point[0] + 1, end_line, container,
                        _signature(dn, lines)))
        qual = f"{container}.{name}" if container else name
        info[dn.id] = (qual, k)
        if k in SCOPE_KINDS:
            defs[dn.id] = (qual, k)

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
            elif lang == "swift" and k == "inherits" and not _is_last_type_id(n):
                k = "type"  # class C: Outer.Base inherits Base; Outer is just a type ref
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
    # emit_signal("name", ...) / connect("name", ...), also self.emit_signal(...)
    # and StringName literals (&"name"): string signal names.
    if parent.type in ("call", "attribute_call") and _txt(n) in ("emit_signal", "connect") \
            and parent.named_children and parent.named_children[0].id == n.id:
        args = n.next_named_sibling
        if args is not None and args.named_children \
                and args.named_children[0].type in ("string", "string_name"):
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

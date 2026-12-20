"""Persistent, incremental symbol index (SQLite, stdlib only).

The index lives at <repo>/.privrepomap/index.db (the directory carries its own
"*" .gitignore). It stores, per indexable file, the definitions and references
produced by privrepomap.extract plus a PageRank score per file.

Freshness without walking the tree on every query:

* every indexed file is stat'ed (mtime + size) -> changed files are re-parsed;
* every directory walked last time is stat'ed: a directory's mtime changes
  when an entry is added, removed or renamed -> full rescan;
* .gitignore / project.godot files are watched -> full rescan.

A warm query therefore costs a few hundred stat() calls and one SQL query.
Heavy imports (tree_sitter, grep_ast, pathspec) happen only when something
actually has to be parsed. No network access.
"""

from __future__ import annotations

import hashlib
import os
import sqlite3
import time
from collections import defaultdict
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

INDEX_DIRNAME = ".privrepomap"
DB_NAME = "index.db"
SCHEMA_VERSION = 1

_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS files(
    id INTEGER PRIMARY KEY, path TEXT UNIQUE NOT NULL, mtime REAL, size INTEGER,
    lang TEXT, godot_root TEXT, rank REAL DEFAULT 0, complete INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS watched(path TEXT PRIMARY KEY, mtime REAL, is_dir INTEGER);
CREATE TABLE IF NOT EXISTS symbols(
    file_id INTEGER NOT NULL, name TEXT NOT NULL, kind TEXT, line INTEGER,
    end_line INTEGER, container TEXT, signature TEXT);
CREATE TABLE IF NOT EXISTS refs(
    file_id INTEGER NOT NULL, name TEXT NOT NULL, kind TEXT, line INTEGER,
    scope TEXT, text TEXT);
CREATE INDEX IF NOT EXISTS symbols_name ON symbols(name);
CREATE INDEX IF NOT EXISTS symbols_name_nocase ON symbols(name COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS symbols_file ON symbols(file_id);
CREATE INDEX IF NOT EXISTS refs_name ON refs(name);
CREATE INDEX IF NOT EXISTS refs_file ON refs(file_id);
"""


def find_root(start: Optional[str] = None) -> Path:
    """Nearest ancestor holding .privrepomap/ or .git, else 'start'.

    Both markers are checked at each level, so a nested checkout (submodule)
    wins over an indexed outer repository.
    """
    here = Path(start or os.getcwd()).resolve()
    if here.is_file():
        here = here.parent
    for cand in (here, *here.parents):
        if (cand / INDEX_DIRNAME / DB_NAME).is_file() or (cand / ".git").exists():
            return cand
    return here


def _queries_fingerprint() -> str:
    """Extractor version + identity (path, size, mtime) of every tags query.

    Cheap enough (a few dozen stat calls) to check on every refresh, so an
    upgraded extractor or an edited query invalidates a warm index.
    """
    from . import extract
    from .scm import _queries_root

    h = hashlib.sha1(f"{SCHEMA_VERSION}:{extract.EXTRACTOR_VERSION}".encode())
    root = _queries_root()
    if root is not None:
        h.update(str(root).encode())
        for sub in sorted(os.scandir(root), key=lambda e: e.name):
            if not sub.is_dir():
                continue
            for e in sorted(os.scandir(sub.path), key=lambda e: e.name):
                if e.name.endswith(".scm"):
                    st = e.stat()
                    h.update(f"{sub.name}/{e.name}:{st.st_size}:{st.st_mtime_ns}".encode())
    return h.hexdigest()


def _grammar_cache_stamp() -> Optional[str]:
    """Identity of the local grammar cache (changes when a grammar is installed)."""
    try:
        from .grammars import cache_dir

        d = cache_dir()
        if d is None:
            return None
        names = sorted(os.listdir(d)) if os.path.isdir(d) else []
        return f"{d}|{os.stat(d).st_mtime_ns if names else 0}|{len(names)}"
    except Exception:
        return None


def _dir_stamp(path: str) -> Optional[str]:
    """Cheap re-check of a stored grammar stamp without importing tslp."""
    d = path.split("|", 1)[0]
    try:
        names = os.listdir(d)
        return f"{d}|{os.stat(d).st_mtime_ns if names else 0}|{len(names)}"
    except OSError:
        return f"{d}|0|0"


def pagerank(nodes: Sequence[int], edges: Dict[Tuple[int, int], float],
             alpha: float = 0.85, max_iter: int = 100, tol: float = 1e-6) -> Dict[int, float]:
    """Weighted power-iteration PageRank (same semantics as repomap.compute_pagerank)."""
    n = len(nodes)
    if n == 0:
        return {}
    out_adj: Dict[int, List[Tuple[int, float]]] = defaultdict(list)
    out_w: Dict[int, float] = defaultdict(float)
    for (u, v), w in edges.items():
        out_adj[u].append((v, w))
        out_w[u] += w
    dangling = [u for u in nodes if out_w[u] == 0.0]
    p = 1.0 / n
    x = {u: p for u in nodes}
    for _ in range(max_iter):
        last = x
        x = dict.fromkeys(nodes, 0.0)
        dsum = alpha * sum(last[u] for u in dangling)
        for u in nodes:
            ow = out_w[u]
            if ow:
                share = alpha * last[u] / ow
                for v, w in out_adj[u]:
                    x[v] += share * w
        base = dsum * p + (1.0 - alpha) * p
        for u in nodes:
            x[u] += base
        if sum(abs(x[u] - last[u]) for u in nodes) < n * tol:
            break
    return x


class Index:
    """Open (and lazily refresh) the index for one repository root."""

    def __init__(self, root: str, db_path: Optional[str] = None):
        self.root = Path(root).resolve()
        self.db_path = Path(db_path) if db_path else self.root / INDEX_DIRNAME / DB_NAME
        # The index holds copies of source lines: keep it owner-only, like a
        # private checkout (dir 0700, db 0600; SQLite gives -wal/-shm the db's mode).
        if db_path is None and self.db_path.parent.is_symlink():
            # Never chmod / write through a link to some other directory.
            raise RuntimeError(f"{self.db_path.parent} is a symlink; refusing to use it as the index dir")
        self.db_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if db_path is None:
            try:
                if self.db_path.parent.stat().st_mode & 0o077:
                    os.chmod(self.db_path.parent, 0o700)
            except OSError:
                pass
        if not self.db_path.exists():
            try:
                os.close(os.open(self.db_path, os.O_CREAT | os.O_WRONLY, 0o600))
            except OSError:
                pass
        ignore = self.db_path.parent / ".gitignore"
        if db_path is None and not ignore.exists():
            try:
                ignore.write_text("# privrepomap local index - never commit\n*\n")
            except OSError:
                pass
        self.conn = sqlite3.connect(str(self.db_path), timeout=10)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA synchronous=NORMAL")
        self.conn.executescript(_SCHEMA)
        self.last_refresh: Dict[str, object] = {}

    # -- meta ------------------------------------------------------------

    def _meta(self, k: str) -> Optional[str]:
        row = self.conn.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
        return row[0] if row else None

    def _set_meta(self, k: str, v: str) -> None:
        self.conn.execute("INSERT OR REPLACE INTO meta(k, v) VALUES(?, ?)", (k, v))

    def close(self) -> None:
        self.conn.close()

    def rel(self, abs_path: str) -> str:
        try:
            return Path(abs_path).resolve().relative_to(self.root).as_posix()
        except ValueError:
            return abs_path

    # -- refresh ---------------------------------------------------------

    def _stale_watch(self) -> bool:
        rows = self.conn.execute("SELECT path, mtime FROM watched").fetchall()
        if not rows:
            return True
        root = str(self.root)
        for path, mtime in rows:
            try:
                st = os.stat(os.path.join(root, path) if path else root)
            except OSError:
                return True
            if st.st_mtime != mtime:
                return True
        return False

    def refresh(self, full: bool = False, rebuild: bool = False) -> Dict[str, object]:
        """Bring the index up to date. Returns stats (parsed, removed, full, ms).

        The query/extractor fingerprint is checked on full scans (which the
        first run, 'privrepomap index', and any tree change trigger), not on
        every warm query.
        """
        t0 = time.perf_counter()
        if not full and not rebuild and self._stale_watch():
            full = True
        fingerprint = _queries_fingerprint()
        if rebuild or fingerprint != self._meta("fingerprint"):
            with self.conn:
                for t in ("files", "symbols", "refs", "watched"):
                    self.conn.execute(f"DELETE FROM {t}")
            full = True
        # Files skipped for a missing grammar: retry once one has been installed
        # (detected via the grammar cache directory; no tslp import when unchanged).
        retry_incomplete = full
        has_incomplete = self.conn.execute(
            "SELECT 1 FROM files WHERE complete=0 LIMIT 1").fetchone() is not None
        grammar_stamp = self._meta("grammar_stamp")
        if has_incomplete and not full:
            if grammar_stamp is None or _dir_stamp(grammar_stamp) != grammar_stamp:
                retry_incomplete = True

        known = {p: (fid, m, s, c) for fid, p, m, s, c in
                 self.conn.execute("SELECT id, path, mtime, size, complete FROM files")}
        to_parse: List[Tuple[str, str]] = []  # (abs, rel)
        removed: List[int] = []
        watched_rows = None
        root = str(self.root)

        if full:
            from .extract import indexable_suffixes
            from .filescan import walk_indexable

            files, dirs, watch = walk_indexable(root, indexable_suffixes())
            seen = set()
            for f in files:
                rel = self.rel(f)
                seen.add(rel)
                try:
                    st = os.stat(f)
                except OSError:
                    continue
                k = known.get(rel)
                if k is None or k[1] != st.st_mtime or k[2] != st.st_size or not k[3]:
                    to_parse.append((f, rel))
            removed = [v[0] for p, v in known.items() if p not in seen]
            if self._godot_projects_changed(watch):
                parse_set = {r for _, r in to_parse}
                for rel in seen:
                    if rel not in parse_set and rel.endswith((".gd", ".tscn", ".tres", ".escn")):
                        to_parse.append((os.path.join(root, rel), rel))
            watched_rows = []
            for p, is_dir in [(d, 1) for d in dirs] + [(w, 0) for w in watch]:
                try:
                    watched_rows.append((self.rel(p) if p != root else "", os.stat(p).st_mtime, is_dir))
                except OSError:
                    pass
        else:
            for rel, (fid, m, s, c) in known.items():
                try:
                    st = os.stat(os.path.join(root, rel))
                except OSError:
                    removed.append(fid)
                    continue
                if st.st_mtime != m or st.st_size != s or (retry_incomplete and not c):
                    to_parse.append((os.path.join(root, rel), rel))

        changed = bool(to_parse or removed)
        if changed or watched_rows is not None:
            with self.conn:
                for fid in removed:
                    self._delete_file(fid)
                self._parse_files(to_parse)
                if watched_rows is not None:
                    self.conn.execute("DELETE FROM watched")
                    self.conn.executemany(
                        "INSERT OR REPLACE INTO watched(path, mtime, is_dir) VALUES(?,?,?)",
                        watched_rows)
                self._set_meta("fingerprint", fingerprint)
                if changed:
                    self._compute_ranks()
        if retry_incomplete or (has_incomplete and grammar_stamp is None):
            still = self.conn.execute(
                "SELECT 1 FROM files WHERE complete=0 LIMIT 1").fetchone() is not None
            stamp = _grammar_cache_stamp() if still else None
            with self.conn:
                if stamp:
                    self._set_meta("grammar_stamp", stamp)
                else:
                    self.conn.execute("DELETE FROM meta WHERE k='grammar_stamp'")
        self.last_refresh = {
            "parsed": len(to_parse), "removed": len(removed), "full": full,
            "ms": round((time.perf_counter() - t0) * 1000, 1),
        }
        return self.last_refresh

    def _godot_projects_changed(self, watch: Iterable[str]) -> bool:
        """True if any project.godot was added, removed, moved or edited."""
        old = {p: m for p, m in self.conn.execute(
            "SELECT path, mtime FROM watched WHERE path LIKE '%project.godot'")}
        new = {}
        for w in watch:
            if w.endswith("project.godot"):
                try:
                    new[self.rel(w)] = os.stat(w).st_mtime
                except OSError:
                    pass
        return old != new

    def update_paths(self, abs_paths: Iterable[str]) -> int:
        """Re-index specific files (the PostToolUse hook path)."""
        from .extract import indexable_suffixes
        from .filescan import is_index_candidate

        sufs = indexable_suffixes()
        todo, gone = [], []
        for p in abs_paths:
            p = str(Path(p).resolve())
            rel = self.rel(p)
            if rel == p:  # outside the root
                continue
            if os.path.exists(p) and is_index_candidate(p, str(self.root), sufs):
                todo.append((p, rel))
            else:
                row = self.conn.execute("SELECT id FROM files WHERE path=?", (rel,)).fetchone()
                if row:
                    gone.append(row[0])
        if not todo and not gone:
            return 0
        with self.conn:
            for fid in gone:
                self._delete_file(fid)
            self._parse_files(todo)
            # Our own write may have changed the directory's mtime. Advance the
            # watch only if the directory holds exactly the entries we know,
            # so a sibling added by something else still triggers a rescan.
            for d in {os.path.dirname(abs_p) for abs_p, _rel in todo}:
                if self._dir_reconciled(d, sufs):
                    drel = self.rel(d) if d != str(self.root) else ""
                    try:
                        self.conn.execute(
                            "UPDATE watched SET mtime=? WHERE path=? AND is_dir=1",
                            (os.stat(d).st_mtime, drel))
                    except OSError:
                        pass
            self._compute_ranks()
        return len(todo) + len(gone)

    def _dir_reconciled(self, d: str, sufs) -> bool:
        """Does directory d contain exactly the indexed files / watched subdirs?"""
        from .filescan import _keep_dir, _load_gitignore, is_index_candidate

        spec = _load_gitignore(self.root)
        try:
            entries = list(os.scandir(d))
        except OSError:
            return False
        drel = self.rel(d) if d != str(self.root) else ""
        prefix = f"{drel}/" if drel else ""
        indexed = {p for (p,) in self.conn.execute(
            "SELECT path FROM files WHERE path LIKE ? ESCAPE '\\'",
            (prefix.replace("%", "\\%").replace("_", "\\_") + "%",))
            if "/" not in p[len(prefix):]}
        watched_dirs = {p for (p,) in self.conn.execute("SELECT path FROM watched WHERE is_dir=1")}
        watched_files = {p for (p,) in self.conn.execute("SELECT path FROM watched WHERE is_dir=0")}
        seen_files = set()
        for e in entries:
            if e.name in (".gitignore", "project.godot") and prefix + e.name not in watched_files:
                return False  # a new config file needs the full rescan
            rel = prefix + e.name
            if e.is_dir(follow_symlinks=False):
                if rel in watched_dirs:
                    continue
                # an unwatched subdir is fine only if the walk would prune it
                if _keep_dir(e.name, d, self.root, spec):
                    return False
            elif is_index_candidate(e.path, str(self.root), sufs, spec):
                seen_files.add(rel)
        return seen_files == indexed

    def _delete_file(self, fid: int) -> None:
        self.conn.execute("DELETE FROM symbols WHERE file_id=?", (fid,))
        self.conn.execute("DELETE FROM refs WHERE file_id=?", (fid,))
        self.conn.execute("DELETE FROM files WHERE id=?", (fid,))

    def _parse_files(self, items: List[Tuple[str, str]]) -> None:
        if not items:
            return
        from . import godot
        from .extract import extract, lang_for
        from .filescan import _looks_binary, read_text

        for abs_p, rel in items:
            try:
                st = os.stat(abs_p)
            except OSError:
                continue
            code = None if _looks_binary(abs_p) else read_text(abs_p)
            if code is None:
                # No longer readable/eligible (e.g. grew past the size cap):
                # drop stale rows rather than keep serving them.
                row = self.conn.execute("SELECT id FROM files WHERE path=?", (rel,)).fetchone()
                if row:
                    self._delete_file(row[0])
                continue
            lang = lang_for(abs_p, code)
            syms, refs, complete = extract(abs_p, rel, code, lang)
            groot = godot.find_project_root(abs_p) if godot.is_godot_file(abs_p) else None
            groot_rel = self.rel(groot) if groot else None
            row = self.conn.execute("SELECT id FROM files WHERE path=?", (rel,)).fetchone()
            if row:
                fid = row[0]
                self.conn.execute("DELETE FROM symbols WHERE file_id=?", (fid,))
                self.conn.execute("DELETE FROM refs WHERE file_id=?", (fid,))
                self.conn.execute(
                    "UPDATE files SET mtime=?, size=?, lang=?, godot_root=?, complete=? WHERE id=?",
                    (st.st_mtime, st.st_size, lang, groot_rel, int(complete), fid))
            else:
                fid = self.conn.execute(
                    "INSERT INTO files(path, mtime, size, lang, godot_root, complete) "
                    "VALUES(?,?,?,?,?,?)",
                    (rel, st.st_mtime, st.st_size, lang, groot_rel, int(complete))).lastrowid
            self.conn.executemany(
                "INSERT INTO symbols(file_id, name, kind, line, end_line, container, signature) "
                "VALUES(?,?,?,?,?,?,?)", [(fid, *s) for s in syms])
            self.conn.executemany(
                "INSERT INTO refs(file_id, name, kind, line, scope, text) VALUES(?,?,?,?,?,?)",
                [(fid, *r) for r in refs])

    def _compute_ranks(self) -> None:
        """File PageRank over ref-file -> def-file edges (distinct names)."""
        from .langs import BRIDGE_DEF_KINDS, BRIDGE_REF_KINDS, family, resolves

        def _in(kinds):
            return "kind IN (%s)" % ",".join(f"'{k}'" for k in kinds)

        files = {fid: (family(lang), groot) for fid, lang, groot in
                 self.conn.execute("SELECT id, lang, godot_root FROM files")}
        defs: Dict[str, List[Tuple[int, int]]] = defaultdict(list)  # name -> [(file, bridgeable)]
        for fid, name, bridgeable in self.conn.execute(
                f"SELECT file_id, name, MAX({_in(BRIDGE_DEF_KINDS)}) FROM symbols "
                "GROUP BY file_id, name"):
            defs[name].append((fid, bridgeable))
        def_fams = {name: {files[f][0] for f, _b in fids} for name, fids in defs.items()}
        edges: Dict[Tuple[int, int], float] = defaultdict(float)
        for rfid, name, rbridge in self.conn.execute(
                f"SELECT file_id, name, MAX({_in(BRIDGE_REF_KINDS)}) FROM refs "
                "GROUP BY file_id, name"):
            targets = defs.get(name)
            if not targets:
                continue
            rfam, rgroot = files[rfid]
            own = rfam in def_fams[name]
            for sfid, sbridge in targets:
                if sfid == rfid:
                    continue
                sfam, sgroot = files[sfid]
                # Same language family, or an interop bridge (Swift -> C) for
                # calls/type uses of functions/types; res:// paths only within
                # their own Godot project.
                if not resolves(rfam, sfam, own):
                    continue
                if rfam != sfam and not (rbridge and sbridge):
                    continue
                if name.startswith("res://") and rgroot != sgroot:
                    continue
                edges[(rfid, sfid)] += 1.0
        nodes = list(files)
        ranks = pagerank(nodes, edges)
        n = max(len(nodes), 1)
        # Normalized so 1.0 == an average file.
        self.conn.executemany("UPDATE files SET rank=? WHERE id=?",
                              [(ranks.get(fid, 0.0) * n, fid) for fid in nodes])

    # -- queries ---------------------------------------------------------

    def missing_grammars(self) -> List[str]:
        return [lang for (lang,) in self.conn.execute(
            "SELECT DISTINCT lang FROM files WHERE complete=0 AND lang IS NOT NULL ORDER BY lang")]

    def note_missing_grammars(self, missing: List[str]) -> bool:
        """Record the missing-grammar set; True when it differs from the last one warned about."""
        key = ",".join(missing)
        if key == (self._meta("warned_grammars") or ""):
            return False
        self._set_meta("warned_grammars", key)
        self.conn.commit()
        return bool(missing)

    def stats(self) -> Dict[str, object]:
        c = self.conn
        langs = dict(c.execute(
            "SELECT COALESCE(lang, 'godot-resource'), COUNT(*) FROM files GROUP BY 1 ORDER BY 2 DESC"))
        kinds = dict(c.execute("SELECT kind, COUNT(*) FROM symbols GROUP BY 1 ORDER BY 2 DESC"))
        rkinds = dict(c.execute("SELECT kind, COUNT(*) FROM refs GROUP BY 1 ORDER BY 2 DESC"))
        incomplete = [p for (p,) in c.execute("SELECT path FROM files WHERE complete=0 LIMIT 20")]
        return {
            "root": str(self.root),
            "files": sum(langs.values()), "languages": langs,
            "symbols": sum(kinds.values()), "symbol_kinds": kinds,
            "refs": sum(rkinds.values()), "ref_kinds": rkinds,
            "missing_grammar_files": incomplete,
        }

    def symbols(self, where: str, params: Sequence = (), limit: int = 1000) -> List[dict]:
        sql = ("SELECT f.path, s.name, s.kind, s.line, s.end_line, s.container, s.signature, f.rank, "
               "f.lang FROM symbols s JOIN files f ON f.id = s.file_id WHERE " + where + " LIMIT ?")
        return [dict(zip(("file", "name", "kind", "line", "end_line", "container",
                          "signature", "rank", "lang"), r))
                for r in self.conn.execute(sql, (*params, limit))]

    def refs(self, where: str, params: Sequence = (), limit: int = 5000) -> List[dict]:
        sql = ("SELECT f.path, r.name, r.kind, r.line, r.scope, r.text, f.rank, f.lang "
               "FROM refs r JOIN files f ON f.id = r.file_id WHERE " + where +
               " ORDER BY f.rank DESC, f.path, r.line LIMIT ?")
        return [dict(zip(("file", "name", "kind", "line", "scope", "text", "rank", "lang"), r))
                for r in self.conn.execute(sql, (*params, limit))]

    def all_tags(self) -> Dict[str, List[Tuple[int, str, str]]]:
        """rel path -> [(line, name, 'def'|'ref')] for the PageRank map."""
        out: Dict[str, List[Tuple[int, str, str]]] = defaultdict(list)
        for path, line, name in self.conn.execute(
                "SELECT f.path, s.line, s.name FROM symbols s JOIN files f ON f.id=s.file_id"):
            out[path].append((line, name, "def"))
        for path, line, name in self.conn.execute(
                "SELECT f.path, r.line, r.name FROM refs r JOIN files f ON f.id=r.file_id"):
            out[path].append((line, name, "ref"))
        return out

    def files(self) -> List[Tuple[str, float]]:
        return list(self.conn.execute("SELECT path, rank FROM files ORDER BY rank DESC, path"))


def open_index(root: Optional[str] = None, refresh: bool = True) -> Index:
    idx = Index(str(find_root(root)))
    if refresh:
        idx.refresh()
    return idx

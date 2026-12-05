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
    """Nearest ancestor holding .privrepomap/ or .git, else 'start'."""
    here = Path(start or os.getcwd()).resolve()
    if here.is_file():
        here = here.parent
    for cand in (here, *here.parents):
        if (cand / INDEX_DIRNAME / DB_NAME).is_file():
            return cand
    for cand in (here, *here.parents):
        if (cand / ".git").exists():
            return cand
    return here


def _queries_fingerprint() -> str:
    """Hash of the extractor version + every bundled tags query."""
    from .extract import EXTRACTOR_VERSION
    from .scm import _queries_root

    h = hashlib.sha1(f"{SCHEMA_VERSION}:{EXTRACTOR_VERSION}".encode())
    root = _queries_root()
    if root is not None:
        for p in sorted(root.rglob("*.scm")):
            try:
                h.update(p.name.encode() + p.read_bytes())
            except OSError:
                pass
    return h.hexdigest()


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
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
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
        fingerprint = _queries_fingerprint() if (full or rebuild) else None
        if rebuild or (fingerprint and fingerprint != self._meta("fingerprint")):
            with self.conn:
                for t in ("files", "symbols", "refs", "watched"):
                    self.conn.execute(f"DELETE FROM {t}")
            full = True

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
            for rel, (fid, m, s, _c) in known.items():
                try:
                    st = os.stat(os.path.join(root, rel))
                except OSError:
                    removed.append(fid)
                    continue
                if st.st_mtime != m or st.st_size != s:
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
                if fingerprint:
                    self._set_meta("fingerprint", fingerprint)
                if changed:
                    self._compute_ranks()
        self.last_refresh = {
            "parsed": len(to_parse), "removed": len(removed), "full": full,
            "ms": round((time.perf_counter() - t0) * 1000, 1),
        }
        return self.last_refresh

    def _godot_projects_changed(self, watch: Iterable[str]) -> bool:
        old = {p: m for p, m in self.conn.execute(
            "SELECT path, mtime FROM watched WHERE path LIKE '%project.godot'")}
        for w in watch:
            if not w.endswith("project.godot"):
                continue
            try:
                m = os.stat(w).st_mtime
            except OSError:
                continue
            if old.get(self.rel(w)) not in (None, m):
                return True
        return False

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
            # A new file changes its directory's mtime; record it so the next
            # query does not mistake our own edit for an unknown change.
            for abs_p, _rel in todo:
                d = os.path.dirname(abs_p)
                drel = self.rel(d) if d != str(self.root) else ""
                try:
                    self.conn.execute("UPDATE watched SET mtime=? WHERE path=? AND is_dir=1",
                                      (os.stat(d).st_mtime, drel))
                except OSError:
                    pass
            self._compute_ranks()
        return len(todo) + len(gone)

    def _delete_file(self, fid: int) -> None:
        self.conn.execute("DELETE FROM symbols WHERE file_id=?", (fid,))
        self.conn.execute("DELETE FROM refs WHERE file_id=?", (fid,))
        self.conn.execute("DELETE FROM files WHERE id=?", (fid,))

    def _parse_files(self, items: List[Tuple[str, str]]) -> None:
        if not items:
            return
        from . import godot
        from .extract import extract, lang_for
        from .filescan import read_text

        for abs_p, rel in items:
            try:
                st = os.stat(abs_p)
            except OSError:
                continue
            code = read_text(abs_p)
            if code is None:
                continue
            lang = lang_for(abs_p)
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
        rows = self.conn.execute(
            """
            WITH r AS (SELECT DISTINCT file_id, name FROM refs),
                 s AS (SELECT DISTINCT file_id, name FROM symbols)
            SELECT r.file_id, s.file_id, COUNT(*)
            FROM r JOIN s ON s.name = r.name
            JOIN files rf ON rf.id = r.file_id
            JOIN files sf ON sf.id = s.file_id
            WHERE r.file_id <> s.file_id
              AND (r.name NOT LIKE 'res://%' OR rf.godot_root IS sf.godot_root)
            GROUP BY r.file_id, s.file_id
            """).fetchall()
        nodes = [fid for (fid,) in self.conn.execute("SELECT id FROM files")]
        ranks = pagerank(nodes, {(u, v): float(w) for u, v, w in rows})
        n = max(len(nodes), 1)
        # Normalized so 1.0 == an average file.
        self.conn.executemany("UPDATE files SET rank=? WHERE id=?",
                              [(ranks.get(fid, 0.0) * n, fid) for fid in nodes])

    # -- queries ---------------------------------------------------------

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
        sql = ("SELECT f.path, s.name, s.kind, s.line, s.end_line, s.container, s.signature, f.rank "
               "FROM symbols s JOIN files f ON f.id = s.file_id WHERE " + where + " LIMIT ?")
        return [dict(zip(("file", "name", "kind", "line", "end_line", "container",
                          "signature", "rank"), r))
                for r in self.conn.execute(sql, (*params, limit))]

    def refs(self, where: str, params: Sequence = (), limit: int = 5000) -> List[dict]:
        sql = ("SELECT f.path, r.name, r.kind, r.line, r.scope, r.text, f.rank "
               "FROM refs r JOIN files f ON f.id = r.file_id WHERE " + where +
               " ORDER BY f.rank DESC, f.path, r.line LIMIT ?")
        return [dict(zip(("file", "name", "kind", "line", "scope", "text", "rank"), r))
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

#!/usr/bin/env python3
"""Golden before/after regression check of what privrepomap finds.

Captures, for each repo, the full index (every file, symbol and reference),
a fixed set of navigation queries (find, refs, callers, callees, impls,
outline, context, impact), both repo maps and search_identifiers, using a
given Python interpreter that has privrepomap installed. Run it once with the
old install and once with the new one, then diff.

    # detached worktrees at each repo's main, outside the repos
    python bench/golden.py worktrees add --src ~/source2026 --dest /tmp/wt FPS-explorer ...
    python bench/golden.py capture --python /old/venv/bin/python --corpus /tmp/wt \
        --out bench/results/golden-before FPS-explorer ...
    python bench/golden.py capture --python .venv/bin/python --corpus /tmp/wt \
        --picks bench/results/golden-before --out bench/results/golden-after FPS-explorer ...
    python bench/golden.py diff bench/results/golden-before bench/results/golden-after
    python bench/golden.py worktrees remove --src ~/source2026 --dest /tmp/wt FPS-explorer ...

The driver is stdlib-only; the 'worker' subcommand runs inside the target
interpreter. Fully local: no network (git LFS smudge is skipped).
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import random
import shutil
import sqlite3
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve()
TYPE_KINDS = ("class", "struct", "protocol", "enum", "interface", "trait")


# ---- worker (runs inside the privrepomap interpreter) -----------------------

def _call(fn, argv):
    buf, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
        try:
            rc = fn(argv)
        except SystemExit as e:  # argparse
            rc = e.code
        except Exception as e:  # keep going; record the failure
            rc = f"EXC {type(e).__name__}: {e}"
    out = buf.getvalue()
    try:
        out = json.loads(out)
    except ValueError:
        pass
    return {"rc": rc, "out": out}


def _dump_db(db: Path) -> dict:
    """The whole index as sorted rows; source text (signatures, ref lines) redacted."""
    from privrepomap.redact import redact

    def red(v):
        return redact(v) if isinstance(v, str) else v

    con = sqlite3.connect(str(db))
    files = [[red(v) for v in r[:4]] + [round(r[4] or 0.0, 6)] for r in con.execute(
        "SELECT path, lang, godot_root, complete, rank FROM files ORDER BY path")]
    syms = sorted([red(v) for v in r] for r in con.execute(
        "SELECT f.path, s.name, s.kind, s.line, s.end_line, s.container, s.signature "
        "FROM symbols s JOIN files f ON f.id = s.file_id"))
    refs = sorted([red(v) for v in r] for r in con.execute(
        "SELECT f.path, r.name, r.kind, r.line, r.scope, r.text "
        "FROM refs r JOIN files f ON f.id = r.file_id"))
    con.close()
    return {"files": files, "symbols": syms, "refs": refs}


def _make_picks(dump: dict, seed: str) -> dict:
    rng = random.Random(seed)
    ref_count: dict = {}
    for r in dump["refs"]:
        ref_count[r[1]] = ref_count.get(r[1], 0) + 1
    names = sorted({s[1] for s in dump["symbols"] if len(s[1]) >= 3
                    and not s[1].startswith(("res://", "include:"))})
    ranked = sorted(names, key=lambda n: (-ref_count.get(n, 0), n))
    mid, rare = ranked[len(ranked) // 4: len(ranked) // 2], ranked[len(ranked) // 2:]
    picks = ranked[:8] + rng.sample(mid, min(6, len(mid))) + rng.sample(rare, min(6, len(rare)))
    types = sorted({s[1] for s in dump["symbols"] if s[2] in TYPE_KINDS})
    inh = {r[1]: 0 for r in dump["refs"] if r[2] == "inherits"}
    for r in dump["refs"]:
        if r[2] == "inherits":
            inh[r[1]] += 1
    impls = sorted(inh, key=lambda n: (-inh[n], n))[:6]
    impls += rng.sample(types, min(4, len(types)))
    members = sorted({f"{s[5]}.{s[1]}" for s in dump["symbols"]
                      if s[5] and s[2] in ("function", "method")})
    files_by_rank = sorted(dump["files"], key=lambda f: (-f[4], f[0]))
    files = [f[0] for f in files_by_rank[:5]]
    rest = [f[0] for f in files_by_rank[5:]]
    files += rng.sample(rest, min(3, len(rest)))
    return {"names": list(dict.fromkeys(picks)), "impls": list(dict.fromkeys(impls)),
            "members": rng.sample(members, min(4, len(members))), "files": files}


def worker(root: str, picks_path: str | None) -> dict:
    from privrepomap.query import main as qmain

    t0 = time.perf_counter()
    shutil.rmtree(Path(root) / ".privrepomap", ignore_errors=True)
    out: dict = {"index": _call(qmain, ["index", "--rebuild", "--json", "--root", root])}
    if isinstance(out["index"]["out"], dict):
        out["index"]["out"].get("refresh", {}).pop("ms", None)
    out["index_ms"] = round((time.perf_counter() - t0) * 1000)
    dump = _dump_db(Path(root) / ".privrepomap" / "index.db")
    if not dump["files"]:
        raise SystemExit(f"{root}: nothing indexed (wrong path?)")
    missing = sorted({f[1] for f in dump["files"] if not f[3]})
    if missing:
        # Two equally empty captures would "match": refuse instead.
        raise SystemExit(f"{root}: grammars missing for {', '.join(map(str, missing))}; "
                         "run `privrepomap setup` for this interpreter first")
    out["db"] = dump
    picks = (json.loads(Path(picks_path).read_text())["picks"] if picks_path
             else _make_picks(dump, Path(root).name))
    out["picks"] = picks
    common = ["--json", "--no-refresh", "-n", "500", "--root", root]
    q: dict = {}
    for n in picks["names"]:
        for cmd in ("find", "refs", "callers", "callees", "context", "impact"):
            q[f"{cmd} {n}"] = _call(qmain, [cmd, n, *common])
    for n in picks["impls"]:
        q[f"impls {n}"] = _call(qmain, ["impls", n, *common])
    for n in picks["members"]:
        q[f"find {n}"] = _call(qmain, ["find", n, *common])
        q[f"context {n}"] = _call(qmain, ["context", n, *common])
    for f in picks["files"]:
        q[f"outline {f}"] = _call(qmain, ["outline", f, *common])
        q[f"impact {f}"] = _call(qmain, ["impact", f, *common])
    out["queries"] = q
    out["map_index"] = _call(qmain, ["map", "--map-tokens", "4096", *common])

    from privrepomap.cli import main as cmain

    out["map_cli"] = _call(cmain, [root, "--root", root, "--map-tokens", "4096"])
    from privrepomap.server import _run_search_identifiers as search

    s = {}
    for n in picks["names"][:8]:
        try:
            s[n] = search(root, n, max_results=50)
        except Exception as e:
            s[n] = f"EXC {type(e).__name__}: {e}"
    out["search"] = s
    try:
        from importlib.metadata import version
        out["versions"] = {p: version(p) for p in
                           ("privrepomap", "tree-sitter-language-pack", "tree-sitter", "grep-ast")}
    except Exception:
        pass
    return out


# ---- driver ------------------------------------------------------------------

def _default_branch(repo: Path) -> str:
    for b in ("main", "master"):
        if subprocess.run(["git", "-C", str(repo), "rev-parse", "--verify", "-q", b],
                          capture_output=True).returncode == 0:
            return b
    raise SystemExit(f"{repo}: no main/master branch")


def cmd_worktrees(a) -> int:
    env = {**os.environ, "GIT_LFS_SKIP_SMUDGE": "1"}
    for name in a.repos:
        src, dest = Path(a.src) / name, Path(a.dest) / name
        if a.action == "add":
            if dest.exists():
                print(f"{name}: exists")
                continue
            br = _default_branch(src)
            subprocess.run(["git", "-C", str(src), "worktree", "add", "--detach", str(dest), br],
                           check=True, env=env, capture_output=True)
            print(f"{name}: {br} -> {dest}")
        else:
            # Benchmark worktrees are detached; one on a branch is someone's work.
            on_branch = subprocess.run(["git", "-C", str(dest), "symbolic-ref", "-q", "HEAD"],
                                       capture_output=True).returncode == 0
            if on_branch or not dest.exists():
                print(f"{name}: skipped ({'on a branch' if on_branch else 'missing'})")
                continue
            shutil.rmtree(dest / ".privrepomap", ignore_errors=True)  # the worker's index
            # No --force: git refuses a worktree with changes, which are not ours to drop.
            r = subprocess.run(["git", "-C", str(src), "worktree", "remove", str(dest)],
                               capture_output=True, text=True)
            print(f"{name}: " + ("removed" if r.returncode == 0
                                 else f"NOT removed: {r.stderr.strip()}"))
    return 0


def cmd_capture(a) -> int:
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    failed = []
    for name in a.repos:
        root = Path(a.corpus) / name
        picks = str(Path(a.picks) / f"{name}.json") if a.picks else None
        argv = [a.python, "-I", str(HERE), "worker", str(root)] + (["--picks", picks] if picks else [])
        t = time.perf_counter()
        (out / f"{name}.json").unlink(missing_ok=True)
        p = subprocess.run(argv, capture_output=True, text=True)
        if p.returncode != 0:
            print(f"{name}: FAILED\n{p.stderr[-2000:]}")
            failed.append(name)
            continue
        (out / f"{name}.json").write_text(p.stdout)
        d = json.loads(p.stdout)
        print(f"{name}: {len(d['db']['files'])} files, {len(d['db']['symbols'])} symbols, "
              f"{len(d['db']['refs'])} refs, {len(d['queries'])} queries "
              f"[{time.perf_counter() - t:.1f}s]")
    if failed:
        print(f"capture FAILED for: {', '.join(failed)}", file=sys.stderr)
        return 1
    return 0


def _diff_list(a: list, b: list, key=lambda r: tuple(map(str, r))):
    """Rows lost and gained, counting duplicates (two identical refs on one line)."""
    ca, cb = Counter(key(r) for r in a), Counter(key(r) for r in b)
    return sorted((ca - cb).elements()), sorted((cb - ca).elements())


def cmd_diff(a) -> int:
    before, after = Path(a.before), Path(a.after)
    report = ["# Golden diff", "", f"before: `{before}`  after: `{after}`", ""]
    total = 0
    vb = va = {}
    names_b = {f.stem for f in before.glob("*.json")}
    names_a = {f.stem for f in after.glob("*.json")}
    if not names_b:
        print(f"no captures in {before}", file=sys.stderr)
        return 2
    for name in sorted(names_a - names_b):
        report.append(f"## {name}: MISSING before")
        total += 1
    for fb in sorted(before / f"{n}.json" for n in names_b):
        fa = after / fb.name
        name = fb.stem
        if not fa.exists():
            report.append(f"## {name}: MISSING after")
            total += 1
            continue
        b, c = json.loads(fb.read_text()), json.loads(fa.read_text())
        lines = []
        for part in ("files", "symbols", "refs"):
            gone, new = _diff_list(b["db"][part], c["db"][part],
                                   key=(lambda r: tuple(map(str, r[:4]))) if part == "files"
                                   else (lambda r: tuple(map(str, r))))
            if gone or new:
                lines.append(f"- **{part}**: {len(gone)} lost, {len(new)} new")
                for r in gone[: a.show]:
                    lines.append(f"  - `-` {' | '.join(r)}")
                for r in new[: a.show]:
                    lines.append(f"  - `+` {' | '.join(r)}")
        rb = {f[0]: f[4] for f in b["db"]["files"]}
        rc = {f[0]: f[4] for f in c["db"]["files"]}
        drift = max((abs(rb[k] - rc[k]) for k in rb.keys() & rc.keys()), default=0.0)
        if drift > 1e-6:
            lines.append(f"- **file ranks**: max drift {drift:.6f}")
        for sect in ("queries", "search"):
            keys = sorted(b[sect].keys() | c[sect].keys())
            changed = [k for k in keys if b[sect].get(k) != c[sect].get(k)]
            if changed:
                lines.append(f"- **{sect}**: {len(changed)}/{len(b[sect])} differ: "
                             + ", ".join(f"`{k}`" for k in changed[: a.show]))
        for m in ("map_index", "map_cli", "index"):
            if b[m] != c[m]:
                lines.append(f"- **{m}** differs")
        total += len(lines)
        vb, va = b.get("versions", {}), c.get("versions", {})
        report.append(f"## {name}: {'identical' if not lines else 'DIFFERS'}"
                      f"  ({len(b['db']['symbols'])} symbols, {len(b['db']['refs'])} refs;"
                      f" index {b['index_ms']} → {c['index_ms']} ms)")
        report += lines + [""]
    report.insert(3, f"versions before: {vb}  \nversions after: {va}\n")
    text = "\n".join(report)
    if a.report:
        Path(a.report).write_text(text)
    print(text)
    return 1 if total else 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("worker")
    s.add_argument("root")
    s.add_argument("--picks")
    s = sub.add_parser("worktrees")
    s.add_argument("action", choices=["add", "remove"])
    s.add_argument("--src", required=True)
    s.add_argument("--dest", required=True)
    s.add_argument("repos", nargs="+")
    s = sub.add_parser("capture")
    s.add_argument("--python", required=True)
    s.add_argument("--corpus", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--picks", help="dir of an earlier capture whose picks to reuse")
    s.add_argument("repos", nargs="+")
    s = sub.add_parser("diff")
    s.add_argument("before")
    s.add_argument("after")
    s.add_argument("--report")
    s.add_argument("--show", type=int, default=15)
    a = p.parse_args(argv)
    if a.cmd == "worker":
        json.dump(worker(a.root, a.picks), sys.stdout, default=str)
        return 0
    return {"worktrees": cmd_worktrees, "capture": cmd_capture, "diff": cmd_diff}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())

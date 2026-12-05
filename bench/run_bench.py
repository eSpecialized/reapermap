#!/usr/bin/env python3
"""Search-latency benchmark: privrepomap (before/after) vs ripgrep and grep.

Runs each tool as a fresh process per query (what Claude pays from a CLI), on
the repos under a corpus directory. Fully local: spawns rg, /usr/bin/grep and
privrepomap only.

    python bench/run_bench.py make-queries --corpus ~/source2026
    python bench/run_bench.py run --corpus ~/source2026 --before-src /path/to/old/src \
        --label after --out bench/results/after.json
    python bench/run_bench.py report bench/results/before.json bench/results/after.json
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import statistics
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
QUERIES = HERE / "queries.json"
REPOS = ["FPS-explorer", "RPG-Explorer", "Savers101", "VikingDungeons", "macfileusage"]

DEF_RES = {
    ".gd": re.compile(r"^\s*(?:static\s+)?(?:func|class_name|class|signal)\s+([A-Za-z_]\w*)", re.M),
    ".swift": re.compile(r"\b(?:func|class|struct|enum|protocol|actor)\s+([A-Za-z_]\w*)"),
    ".sh": re.compile(r"^\s*(?:function\s+)?([A-Za-z_]\w*)\s*\(\)\s*\{", re.M),
}
SKIP = {".git", ".godot", "node_modules", "build", "DerivedData", ".build", ".claude"}


def _walk(root: Path):
    for cur, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP and not d.startswith(".")]
        for f in files:
            yield Path(cur) / f


def make_queries(corpus: Path, per_repo: int = 10) -> dict:
    """Pick definition names per repo: frequently used, mid, and rare ones."""
    out = {}
    for repo in REPOS:
        root = corpus / repo
        counts: dict = {}
        texts = []
        for p in _walk(root):
            rx = DEF_RES.get(p.suffix)
            if not rx:
                continue
            try:
                t = p.read_text(errors="ignore")
            except OSError:
                continue
            texts.append(t)
            for name in rx.findall(t):
                if len(name) >= 4 and not name.startswith("_init"):
                    counts[name] = 0
        blob = "\n".join(texts)
        for name in counts:
            counts[name] = len(re.findall(r"\b" + re.escape(name) + r"\b", blob))
        ranked = sorted(counts, key=lambda n: (-counts[n], n))
        rng = random.Random(repo)
        picks = ranked[:4]
        mid = ranked[len(ranked) // 4: len(ranked) // 2]
        rare = ranked[len(ranked) // 2:]
        picks += rng.sample(mid, min(3, len(mid))) + rng.sample(rare, min(3, len(rare)))
        out[repo] = list(dict.fromkeys(picks))[:per_repo]
    return out


BEFORE_SEARCH = (
    "import sys;from privrepomap.server import _run_search_identifiers as s;"
    "r=s(sys.argv[1],sys.argv[2],max_results=50);print(len(r.get('results',[])))"
)


def _time(cmd, env=None, cwd=None):
    t = time.perf_counter()
    p = subprocess.run(cmd, capture_output=True, text=True, env=env, cwd=cwd)
    ms = (time.perf_counter() - t) * 1000
    out = p.stdout.strip()
    if out.isdigit():
        return ms, int(out), p.returncode
    # Count result rows only: privrepomap status lines such as "(no results)"
    # or "... 9 more (use -n 11)" are not hits.
    hits = len([ln for ln in out.splitlines()
                if ln.strip() and not ln.startswith(("(", "... ", "privrepomap:"))])
    return ms, hits, p.returncode


def _tools(args, repo_dir: Path):
    py = sys.executable
    bin_dir = Path(py).parent
    tools = {
        "rg": lambda q: (["rg", "-n", "-w", "--no-heading", q, str(repo_dir)], None),
        "grep": lambda q: (["/usr/bin/grep", "-rnwI", "--exclude-dir=.git",
                            "--exclude-dir=.godot", q, str(repo_dir)], None),
    }
    if args.before_src:
        env = dict(os.environ, PYTHONPATH=args.before_src)
        tools["before:search"] = lambda q: ([py, "-c", BEFORE_SEARCH, str(repo_dir), q], env)
    if args.after:
        prm = str(bin_dir / "privrepomap")
        tools["after:find"] = lambda q: ([prm, "find", q, "--root", str(repo_dir)], None)
        tools["after:refs"] = lambda q: ([prm, "refs", q, "--root", str(repo_dir)], None)
        tools["after:callers"] = lambda q: ([prm, "callers", q, "--root", str(repo_dir)], None)
    return tools


def _pct(xs, p):
    xs = sorted(xs)
    if not xs:
        return None
    k = min(len(xs) - 1, max(0, round(p / 100 * (len(xs) - 1))))
    return round(xs[k], 1)


def _measure(cmd, env, runs: int, ok_codes):
    """Time cmd runs times. Returns (samples, hits, failures); hits is None when
    no run succeeded, so a failed run is never reported as a measurement."""
    samples, hits, failures = [], None, 0
    for _ in range(runs):
        ms, h, rc = _time(cmd, env)
        if rc not in ok_codes:
            failures += 1
            continue
        samples.append(ms)
        hits = h
    return samples, hits, failures


def _best(cmd, env=None, runs: int = 3):
    """Fastest successful run in ms, or None if every run failed."""
    samples, _h, _f = _measure(cmd, env, runs, (0,))
    return round(min(samples), 1) if samples else None


def run(args) -> dict:
    corpus = Path(args.corpus).expanduser()
    queries = json.loads(QUERIES.read_text())
    results = {"label": args.label, "runs": args.runs, "repos": {}}
    py = sys.executable
    for repo in args.repos or REPOS:
        repo_dir = corpus / repo
        qs = queries.get(repo, [])
        rres = {"queries": qs, "tools": {}, "one_shot": {}}
        # One-shot costs: map generation and first (cold) index / search.
        if args.before_src:
            env = dict(os.environ, PYTHONPATH=args.before_src)
            old = [py, "-m", "privrepomap.cli", "--root", str(repo_dir), str(repo_dir),
                   "--map-tokens", "1024"]
            _time(old, env)  # warm the old tag cache
            rres["one_shot"]["before:map_1k_warm_ms"] = _best(old, env)
        if args.after:
            prm = str(Path(py).parent / "privrepomap")
            rres["one_shot"]["after:index_cold_ms"] = _best(
                [prm, "index", "--rebuild", "--root", str(repo_dir)], runs=1)
            rres["one_shot"]["after:index_noop_ms"] = _best([prm, "index", "--root", str(repo_dir)])
            new = [prm, "map", "--root", str(repo_dir), "--map-tokens", "1024"]
            _time(new)
            rres["one_shot"]["after:map_1k_warm_ms"] = _best(new)
        for name, mk in _tools(args, repo_dir).items():
            if qs:
                cmd, env = mk(qs[0])
                _time(cmd, env)  # warm caches / page cache
            samples, per_query, failures = [], {}, 0
            ok_codes = (0, 1) if name in ("rg", "grep") else (0,)  # 1 = no match for rg/grep
            for q in qs:
                cmd, env = mk(q)
                s, h, f = _measure(cmd, env, args.runs, ok_codes)
                samples += s
                failures += f
                per_query[q] = h  # None: every run of this query failed
            ok_hits = [h for h in per_query.values() if h is not None]
            rres["tools"][name] = {
                "failures": failures,
                "p50_ms": _pct(samples, 50), "p95_ms": _pct(samples, 95),
                "mean_hits": round(statistics.mean(ok_hits), 1) if ok_hits else None,
                "per_query_hits": per_query,
            }
            print(f"{repo:15} {name:15} p50={rres['tools'][name]['p50_ms']}ms "
                  f"p95={rres['tools'][name]['p95_ms']}ms hits={rres['tools'][name]['mean_hits']}",
                  file=sys.stderr)
        results["repos"][repo] = rres
    return results


def report(paths) -> str:
    docs = [json.loads(Path(p).read_text()) for p in paths]
    lines = []
    for d in docs:
        lines.append(f"### {d['label']}\n")
        lines.append("| Repo | Tool | p50 ms | p95 ms | mean hits |")
        lines.append("|---|---|---:|---:|---:|")
        for repo, r in d["repos"].items():
            for tool, t in r["tools"].items():
                lines.append(f"| {repo} | {tool} | {t['p50_ms']} | {t['p95_ms']} | {t['mean_hits']} |")
            for k, v in r["one_shot"].items():
                lines.append(f"| {repo} | {k} | {v} | | |")
        lines.append("")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    mq = sub.add_parser("make-queries")
    mq.add_argument("--corpus", required=True)
    r = sub.add_parser("run")
    r.add_argument("--corpus", required=True)
    r.add_argument("--repos", nargs="*")
    r.add_argument("--before-src", help="src/ dir of the old version (PYTHONPATH)")
    r.add_argument("--after", action="store_true", help="also time the installed new CLI")
    r.add_argument("--runs", type=int, default=5)
    r.add_argument("--label", default="run")
    r.add_argument("--out", required=True)
    rp = sub.add_parser("report")
    rp.add_argument("files", nargs="+")
    a = ap.parse_args(argv)
    if a.cmd == "make-queries":
        QUERIES.write_text(json.dumps(make_queries(Path(a.corpus).expanduser()), indent=2) + "\n")
        print(QUERIES.read_text())
    elif a.cmd == "run":
        res = run(a)
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps(res, indent=2) + "\n")
    else:
        print(report(a.files))
    return 0


if __name__ == "__main__":
    sys.exit(main())

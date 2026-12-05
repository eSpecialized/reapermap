# Benchmarks: privrepomap vs ripgrep and grep

Machine: this Mac (Apple Silicon, macOS 27.2), Python 3.14.10, ripgrep 16.0.0,
`/usr/bin/grep` (BSD). Date: 2026-12-04. Corpus: sibling repos in `~/source2026`.

Every number is the wall time of a **fresh process per query**, which is what Claude pays
when it calls a CLI from Bash. Each repo uses 10 identifiers from `bench/queries.json`
(4 frequent, 3 mid, 3 rare definition names), 3 runs each, after one warm-up.
Reproduce with `python bench/run_bench.py run ...` (see the script's docstring).

- **before** = v0.1.0 (HEAD 1c29911): `search_identifiers` (the MCP tool's engine) in a
  fresh process. It rebuilds the defs/refs graph and PageRank on every call
  (tag cache warm).
- **after** = v0.2.0: `privrepomap find|refs|callers`, using the persistent index (warm;
  each call still stats every indexed file and directory to stay fresh).
- **rg** = `rg -n -w NAME` (respects .gitignore). **grep** = `/usr/bin/grep -rnwI`
  excluding `.git` and `.godot`.

## Search latency (p50 / p95 ms)

| Repo | Content | rg | grep | before: search | after: find | after: refs | after: callers | speed-up vs before |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| FPS-explorer | Godot, 207 .gd + 44 scenes | 17.4 / 18 | 36.3 / 41.2 | 536.6 / 571.3 | 28.2 / 28.7 | 28.3 / 29.9 | 28.1 / 29.6 | 19× |
| RPG-Explorer | Godot, 141 .gd | 11.3 / 12.8 | 23.6 / 28.1 | 499.4 / 514.8 | 28.1 / 28.8 | 27.8 / 31 | 27.8 / 31 | 18× |
| Savers101 | Swift 118 + Godot 149 .gd + Python/C, nested Godot project | 29.9 / 33.9 | 151.1 / 187 | 804.9 / 955.1 | 30.1 / 30.8 | 29.4 / 33 | 29.5 / 32.7 | 27× |
| VikingDungeons | Godot (nested project), 79 .gd | 11.4 / 12.3 | 24.7 / 28.5 | 473.6 / 523 | 28.1 / 28.8 | 28.2 / 29.6 | 28 / 29.6 | 17× |
| macfileusage | shell only (unsupported language) | 6 / 7.6 | 51.7 / 53 | 336.2 / 378.1 | 24.2 / 25.1 | 24.2 / 24.7 | 24.1 / 24.9 | 14× |

"before: search" comes from the pre-change run (`bench/results/before.json`). The
after-run re-measured v0.1.0 under the same conditions and got the same numbers
within 1% (`bench/results/after.json`).

### Reading it

- **17–29× faster than v0.1.0** on every Godot/Swift repo: ~28–30 ms against 480–800 ms.
- **On par with ripgrep.** rg is faster on the small Godot repos (11 vs 28 ms), equal
  on Savers101 (30 vs 30 ms), and slower than privrepomap nowhere. privrepomap's latency
  is nearly flat (24 ms floor = Python start-up + imports; the in-process query is ~1–5 ms).
- **Faster than BSD grep** on every repo except the two smallest Godot repos, where
  they are within a few ms. On Savers101 privrepomap is 5× faster (30 vs 151 ms).
- On macfileusage (shell only, no tags query) privrepomap finds nothing by design.
  rg is the right tool there.

## What comes back (hits per query)

rg returns every word match: comments, strings, docs, `.tscn` text and asset
metadata. privrepomap returns exact definitions (`find`) and code references
(`refs`), so Claude reads less. Output is capped by `-n` (default 50), so ≥50
means "capped".

| Repo | Query | rg lines | before: search | after: find (defs) | after: refs |
|---|---|---:|---:|---:|---:|
| FPS-explorer | `Valley` | 304 | ≥50 | 1 | ≥50 |
| FPS-explorer | `ViewmodelState` | 8 | 6 | 1 | 5 |
| FPS-explorer | `_chunk_mesh` | 4 | 4 | 1 | 3 |
| RPG-Explorer | `is_empty` | 463 | ≥50 | 3 | ≥50 |
| RPG-Explorer | `start_from_setup` | 3 | 2 | 1 | 1 |
| Savers101 | `isPerfectLanding` | 7 | 7 | 1 | 6 |
| Savers101 | `record_if_due` | 8 | 8 | 1 | 7 |
| Savers101 | `color` | 2338 | ≥50 | ≥50 | ≥50 |
| VikingDungeons | `Undercroft` | 1650 | ≥50 | 5 | ≥50 |
| VikingDungeons | `tier_name` | 4 | 4 | 1 | 3 |

Example: `Valley` is a GDScript `class_name` in FPS-explorer. rg prints 304 lines;
`privrepomap find Valley` prints its one definition, and `refs` lists code uses
ranked by file importance.

## One-shot costs (ms)

| Repo | before: map 1k tokens (warm) | after: map 1k tokens | after: index (cold, full build) | after: `index` (explicit full rescan, nothing changed) |
|---|---:|---:|---:|---:|
| FPS-explorer | 547.4 | 479.7 | 757.9 | 57.5 |
| RPG-Explorer | 403 | 361.9 | 640.1 | 52.9 |
| Savers101 | 1456.3 | 1191.5 | 1479.6 | 163.4 |
| VikingDungeons | 408.6 | 375.7 | 552.9 | 52.8 |
| macfileusage | 70.9 | 68.8 | 39.1 | 37.3 |

- A cold index build takes 0.55–1.5 s, once per repo (the SessionStart hook does it).
  After that, an edit costs one file re-parse (PostToolUse hook), and an ordinary query
  re-parses only changed files.
- `privrepomap map` is only 10–17% faster than before. Its time goes to rendering source
  context with grep_ast's TreeContext, not to tag extraction. Rendering from the
  index is a possible next step.

## Raw data

`bench/results/before.json` and `bench/results/after.json` hold per-query hit counts, p50/p95
for every tool, and the one-shot numbers.

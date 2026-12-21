"""`privrepomap setup`: one-time provisioning after `uv tool install`.

    privrepomap setup [LANG ...]        download tree-sitter grammars (network, once)
    privrepomap setup --claude --codex  also register privrepomap-mcp with those hosts
                                        (MCP only; the Claude Code plugin already
                                        provides the server, so use one or the other)
    privrepomap setup --dry-run         print what would happen, change nothing
    privrepomap setup --check           offline doctor: versions, PATH, grammars

The grammar download is the only networked step, the same one
`privrepomap-fetch-grammars` performs. Host registration shells out to the
host's own CLI (`claude mcp add`, `codex mcp add`) with an absolute path to
`privrepomap-mcp`, so GUI-launched hosts do not depend on the shell PATH.

Stdlib-only at import time; grammar helpers are imported lazily.
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence

# Languages with fixture-verified support (docs/languages/*/SUPPORTS.md).
VERIFIED_LANGUAGES = ("c", "cpp", "gdscript", "javascript", "python", "swift")
SERVER_NAME = "privrepomap"
SCRIPTS = ("privrepomap", "privrepomap-mcp", "privrepomap-fetch-grammars")


def _version() -> str:
    try:
        from importlib.metadata import version

        return version("privrepomap")
    except Exception:
        return "unknown"


def resolve_script(name: str) -> Optional[str]:
    """Absolute path to one of our console scripts.

    PATH wins (for `uv tool install` that is ~/.local/bin/<name>, which stays
    valid across `uv tool upgrade`); otherwise the script next to the running
    interpreter (a venv that is not on PATH).
    """
    found = shutil.which(name)
    if found:
        return str(Path(found).absolute())
    sibling = Path(sys.executable).parent / name
    if sibling.is_file():
        return str(sibling.absolute())
    return None


def host_commands(mcp_path: str) -> Dict[str, List[str]]:
    return {
        "claude": ["claude", "mcp", "add", "--scope", "user", SERVER_NAME, "--", mcp_path],
        "codex": ["codex", "mcp", "add", SERVER_NAME, "--", mcp_path],
    }


def _fmt(argv: Sequence[str]) -> str:
    import shlex

    return " ".join(shlex.quote(a) for a in argv)


def check(out: Callable[[str], None] = print) -> int:
    """Report the installation state without touching the network or any file."""
    from .grammars import installed_languages

    out(f"privrepomap {_version()} (python {sys.version.split()[0]}: {sys.executable})")
    for name in SCRIPTS:
        on_path = shutil.which(name)
        where = resolve_script(name)
        if on_path:
            out(f"  {name}: {on_path}")
        elif where:
            out(f"  {name}: {where} (not on PATH; run `uv tool update-shell` or add its dir)")
        else:
            out(f"  {name}: NOT FOUND")
    installed = set(installed_languages())
    missing = [lang for lang in VERIFIED_LANGUAGES if lang not in installed]
    out(f"  grammars installed: {', '.join(sorted(installed)) or '(none)'}")
    cache = _cache_dir()
    if missing:
        out(f"  grammars missing (verified set): {', '.join(missing)}; "
            f"run `privrepomap setup {' '.join(missing)}`")
        stale = _other_pack_caches(cache)
        if stale:
            out(f"  grammars from other language-pack versions ({', '.join(stale)}) are not "
                f"used by this one; `privrepomap setup` fetches them for it")
    if cache:
        out(f"  grammar cache: {cache}")
    for host in ("claude", "codex"):
        out(f"  {host} CLI: {shutil.which(host) or 'not found'}")
    return 0 if installed else 1


def _other_pack_caches(cache: Optional[str]) -> List[str]:
    """Version dirs beside this pack's cache that hold grammars (e.g. after an upgrade)."""
    if not cache:
        return []
    here = Path(cache)
    ver_dir = here.parent if here.name == "libs" else here
    def has_grammars(d: Path) -> bool:
        # Only pack version dirs (v2.2.0/libs/...), never a recursive walk of
        # whatever else sits beside a user-chosen cache dir.
        if not re.fullmatch(r"v\d+(\.\d+)*", d.name):
            return False
        return any(f.suffix in (".so", ".dylib", ".dll") for f in (d / "libs").glob("*"))

    try:
        return sorted(d.name for d in ver_dir.parent.iterdir()
                      if d.is_dir() and d != ver_dir and has_grammars(d))
    except OSError:
        return []


def _cache_dir() -> Optional[str]:
    from .grammars import cache_dir

    return cache_dir()


def register_hosts(hosts: Sequence[str], dry_run: bool,
                   out: Callable[[str], None] = print) -> int:
    mcp = resolve_script("privrepomap-mcp")
    if mcp is None:
        out("error: privrepomap-mcp not found; reinstall with "
            "`uv tool install --python 3.13 git+https://github.com/eSpecialized/reapermap`")
        return 1
    rc = 0
    for host in hosts:
        argv = host_commands(mcp)[host]
        if dry_run:
            out(f"would run: {_fmt(argv)}")
            continue
        if shutil.which(host) is None:
            out(f"{host} CLI not found; register manually later with:\n  {_fmt(argv)}")
            continue
        out(f"running: {_fmt(argv)}")
        res = subprocess.run(argv, capture_output=True, text=True)
        if res.returncode == 0:
            out(f"registered MCP server '{SERVER_NAME}' with {host}")
        else:
            detail = (res.stderr or res.stdout or "").strip()
            out(f"{host} registration failed ({res.returncode}): {detail}\n"
                f"  If it is already registered, remove it first "
                f"(`{host} mcp remove {SERVER_NAME}`) or leave it as is.")
            rc = 1
    return rc


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        prog="privrepomap setup",
        description="One-time setup: download tree-sitter grammars (the only networked "
                    "step) and optionally register the MCP server with Claude Code / Codex.")
    ap.add_argument("languages", nargs="*",
                    help=f"grammars to fetch (default: {' '.join(VERIFIED_LANGUAGES)})")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--all-grammars", action="store_true",
                   help="fetch every language privrepomap has a tags query for")
    g.add_argument("--no-grammars", action="store_true", help="skip the grammar download")
    ap.add_argument("--claude", action="store_true",
                    help="register privrepomap-mcp with Claude Code (user scope)")
    ap.add_argument("--codex", action="store_true", help="register privrepomap-mcp with Codex")
    ap.add_argument("--dry-run", action="store_true", help="print the plan, change nothing")
    ap.add_argument("--check", action="store_true",
                    help="offline: report versions, PATH, installed grammars; change nothing")
    args = ap.parse_args(argv)
    if args.languages and (args.all_grammars or args.no_grammars):
        ap.error("language names cannot be combined with --all-grammars or --no-grammars")

    if args.check:
        return check()

    rc = 0
    if not args.no_grammars:
        from . import grammars

        if args.all_grammars:
            langs = grammars._default_languages()
        else:
            langs = sorted(set(args.languages or VERIFIED_LANGUAGES))
        if args.dry_run:
            print(f"would download grammars (network): {' '.join(langs)}")
        else:
            print(f"Downloading tree-sitter grammars (this step uses the network): "
                  f"{' '.join(langs)}")
            try:
                count = grammars.fetch(langs)
                print(f"Installed {count} grammar(s).")
            except Exception as err:
                print(f"grammar download failed: {err}", file=sys.stderr)
                rc = 1

    hosts = [h for h, on in (("claude", args.claude), ("codex", args.codex)) if on]
    if hosts:
        rc = register_hosts(hosts, args.dry_run) or rc
    else:
        mcp = resolve_script("privrepomap-mcp") or "privrepomap-mcp"
        if shutil.which("claude"):
            print("Claude Code: install the plugin (hooks + skill + MCP server):\n"
                  "  claude plugin marketplace add eSpecialized/reapermap\n"
                  "  claude plugin install privrepomap@reapermap\n"
                  "or, for the MCP server only (not both: the plugin already provides it),\n"
                  f"  {_fmt(host_commands(mcp)['claude'])}   # same as setup --claude")
        if shutil.which("codex"):
            print("Codex: register the MCP server with\n"
                  f"  {_fmt(host_commands(mcp)['codex'])}   # same as setup --codex")
    if not args.dry_run and rc == 0:
        print("Done. Check the install any time (offline): privrepomap setup --check")
    return rc


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())

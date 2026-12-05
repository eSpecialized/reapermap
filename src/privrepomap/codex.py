"""Optional Codex SessionStart hook for a compact, checkout-scoped map."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

from .filescan import find_checkout, find_src_files


def session_start() -> None:
    try:
        payload = json.load(sys.stdin)
        root = find_checkout(payload["cwd"])
        if root is None:
            return

        from .repomap import RepoMap

        mapper = RepoMap(
            root=str(root), map_tokens=650, map_mul_no_files=1,
            checkout_only=True,
            output_handler_funcs={level: lambda _: None for level in ("info", "warning", "error")},
        )
        content, _ = mapper.get_repo_map(other_files=find_src_files(str(root)))
        if content:
            print(json.dumps({
                "hookSpecificOutput": {
                    "hookEventName": "SessionStart",
                    "additionalContext": f"Reapermap structural overview:\n{content}",
                },
            }))
    except Exception as exc:
        print(f"Reapermap skipped the session map ({type(exc).__name__}).", file=sys.stderr)


def bind_checkout(destination: Path) -> None:
    root = find_checkout(os.getcwd())
    if root is None:
        raise SystemExit("Run Reapermap bind from inside a Git checkout.")
    with NamedTemporaryFile(dir=destination.parent, mode="w", encoding="utf-8",
                            delete=False) as handle:
        pending = Path(handle.name)
        try:
            json.dump(str(root), handle)
            handle.close()
            pending.replace(destination)
        finally:
            pending.unlink(missing_ok=True)
    print(f"Reapermap MCP is bound to {root}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(prog="reapermap")
    parser.add_argument("--bind", type=Path)
    args = parser.parse_args()
    if args.bind is None:
        session_start()
    else:
        bind_checkout(args.bind)

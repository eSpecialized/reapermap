"""Optional Codex SessionStart hook for a compact, checkout-scoped map."""

from __future__ import annotations

import argparse
from contextlib import closing
import json
import os
import signal
import sqlite3
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

from .filescan import find_checkout

SESSION_MAP_SECONDS = 3.5


class _SessionMapTimedOut(BaseException):
    """Interrupt the optional startup map even inside parser error handlers."""


def _time_out_map(_signum, _frame) -> None:
    raise _SessionMapTimedOut


def read_bound_checkout(checkout_file: Path) -> Path | None:
    try:
        checkout = json.loads(checkout_file.read_text(encoding="utf-8"))
        return Path(checkout) if isinstance(checkout, str) and os.path.isabs(checkout) else None
    except (OSError, ValueError):
        return None


def _startup_context(root: Path) -> dict:
    """Render a compact view from an existing index without scanning the repo."""
    index_path = root / ".privrepomap" / "index.db"
    if not index_path.is_file() or index_path.is_symlink():
        return {}
    uri = f"{index_path.as_uri()}?mode=ro"
    try:
        with closing(sqlite3.connect(uri, uri=True, timeout=0.25)) as conn:
            files = conn.execute(
                "SELECT id, path FROM files WHERE lang IS NOT NULL "
                "ORDER BY rank DESC LIMIT 12"
            ).fetchall()
            count = conn.execute("SELECT COUNT(*) FROM files").fetchone()[0]
            if not files:
                return {}
            rows = []
            for file_id, path in files:
                symbols = conn.execute(
                    "SELECT name, kind FROM symbols WHERE file_id=? AND kind IN "
                    "('class','struct','protocol','interface','enum','actor','extension',"
                    "'signal','function','method','autoload') ORDER BY "
                    "CASE WHEN kind IN ('class','struct','protocol','interface','enum',"
                    "'actor','autoload') THEN 0 WHEN kind='signal' THEN 1 ELSE 2 END, line LIMIT 8",
                    (file_id,),
                ).fetchall()
                names = ", ".join(
                    name if kind in ("function", "method") else f"{name} ({kind})"
                    for name, kind in symbols
                )
                rows.append(f"  {path}: {names}")
    except (OSError, sqlite3.Error):
        return {}
    content = f"Existing Reapermap index: {count} files.\n" + "\n".join(rows)
    return {
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": f"Reapermap structural overview:\n{content}",
        },
    }


def session_start(checkout_file: Path) -> None:
    previous_handler = signal.signal(signal.SIGALRM, _time_out_map)
    try:
        signal.setitimer(signal.ITIMER_REAL, SESSION_MAP_SECONDS)
        payload = json.load(sys.stdin)
        root = find_checkout(payload["cwd"])
        if root is None or root != read_bound_checkout(checkout_file):
            return
        result = _startup_context(root)
    except _SessionMapTimedOut:
        result = {
            "systemMessage": "Reapermap ran out of time for the startup map. "
            "Use repo_map when you need an overview.",
        }
    except Exception as exc:
        print(f"Reapermap skipped the session map ({type(exc).__name__}).", file=sys.stderr)
        return
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous_handler)
    if result:
        print(json.dumps(result))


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
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--bind", type=Path)
    mode.add_argument("--session-start", type=Path)
    args = parser.parse_args()
    if args.bind is None:
        session_start(args.session_start)
    else:
        bind_checkout(args.bind)

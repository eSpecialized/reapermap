"""Console entry point: route subcommands to the fast index CLI.

'privrepomap find ...' (and the other navigation subcommands) must not pay for
importing networkx / grep_ast / tree_sitter, so dispatch happens here before
anything heavy is imported. Anything else is the original map CLI.
"""

from __future__ import annotations

import sys
from typing import List, Optional

SUBCOMMANDS = {
    "find", "refs", "callers", "callees", "impls", "outline", "context",
    "impact", "index", "stats", "map", "hook", "claude-install", "setup",
}


def main(argv: Optional[List[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] in SUBCOMMANDS:
        from .query import main as query_main

        return query_main(args)
    from .cli import main as cli_main

    return cli_main(args)


if __name__ == "__main__":
    sys.exit(main())

# privrepomap (Claude Code plugin)

User-wide privrepomap for Claude Code:

- **SessionStart hook**: refreshes the repo's `.privrepomap/` index and injects a compact
  orientation (central files, key symbols, the command cheat-sheet).
- **PostToolUse hook** (`Edit|Write|MultiEdit|NotebookEdit`): re-indexes the edited file.
- **Skill** `privrepomap`: when to use `find` / `refs` / `callers` / `impls` / `context` /
  `impact` instead of `rg`.
- **MCP server** `privrepomap` (`repo_map`, `search_identifiers`) over stdio.

The plugin carries no runtime. It runs `privrepomap` and `privrepomap-mcp` from `PATH`,
so install those first (no venv to manage):

```bash
uv tool install --python 3.13 git+https://github.com/eSpecialized/reapermap
privrepomap setup          # one-time grammar download, the only networked step
```

Then install the plugin:

```bash
claude plugin marketplace add eSpecialized/reapermap
claude plugin install privrepomap@reapermap
```

Without `privrepomap` on `PATH` the hooks do nothing and the MCP server fails to start;
`privrepomap setup --check` diagnoses the install offline.

The hooks index only Git checkouts (or directories that already have `.privrepomap/`), so
opening Claude Code in `~` does not scan it. If a repo also uses the committed per-repo
hooks from `privrepomap claude-install`, the plugin's hooks stay quiet there so nothing runs
twice. The plugin already provides the MCP server: do not also run `privrepomap setup --claude`.

## Install

Install [uv](https://docs.astral.sh/uv/), then install this release. uv creates the
environment and can supply Python 3.13 itself; there is no virtual environment to manage.

```sh
uv tool install --python 3.13 ./privrepomap-*-py3-none-any.whl   # the wheel attached here
# or, without downloading the wheel by hand:
uv tool install --python 3.13 "git+https://github.com/eSpecialized/reapermap@<this tag>"
privrepomap setup          # one-time grammar download: the only networked step
privrepomap setup --check  # offline check of PATH, versions and grammars
```

After setup the CLI and the stdio MCP server (`privrepomap-mcp`) run offline from the
local grammar cache. Add grammars with `privrepomap setup <language>`.

- **Claude Code:** `claude plugin marketplace add eSpecialized/reapermap`, then
  `claude plugin install privrepomap@reapermap` (hooks, skill and MCP server).
  For the MCP server only: `privrepomap setup --claude`.
- **Codex:** `privrepomap setup --codex` registers the MCP server. For the full plugin, see the
  [Codex desktop plugin](https://github.com/eSpecialized/reapermap#codex-desktop-plugin) section.

See [CHANGELOG.md](https://github.com/eSpecialized/reapermap/blob/main/CHANGELOG.md) for what
changed. The attached coverage workbook records the tested commit, Python-engine statement
and branch coverage, and the six language fixture checks.

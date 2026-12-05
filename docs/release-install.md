## Install the wheel

Download the `privrepomap-*-py3-none-any.whl` file from this release. In the
download directory, run these commands with Python 3.11 or newer.

```sh
python3 -m venv reapermap-env
reapermap-env/bin/python -m pip install ./privrepomap-*-py3-none-any.whl
reapermap-env/bin/privrepomap-fetch-grammars gdscript swift c cpp python javascript
```

The package install and the explicit grammar setup need network access. The CLI
and stdio MCP server use the installed grammar cache for subsequent offline use.
Add other grammars as needed with `privrepomap-fetch-grammars <language>`.

For the Codex desktop plugin, see the [project's installation instructions](https://github.com/eSpecialized/reapermap#codex-desktop-plugin).
The attached coverage workbook records the tested commit, Python-engine statement
and branch coverage, and the six language fixture checks.

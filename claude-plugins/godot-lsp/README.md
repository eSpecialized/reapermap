# godot-lsp (Claude Code plugin)

Gives Claude Code GDScript code intelligence (diagnostics after edits, the `LSP`
navigation tool) from the **Godot editor's built-in language server**.

Claude Code runs plugin language servers over stdio; Godot serves LSP over TCP
(`127.0.0.1:6005`) while the editor is open. `bin/godot_lsp_bridge.py` relays
between the two (stdlib-only Python) and points the session at the nearest
`project.godot`, so nested projects work.

## Install

```bash
claude plugin marketplace add /Users/wthomps/source2026/reapermap/claude-plugins
claude plugin install godot-lsp@privrepomap-local
```

## Use

1. Open the project in the Godot editor (Editor Settings → Network → Language
   Server: enabled, port 6005, the default).
2. Start `claude` in the repo. Without a running editor the bridge acts as an
   empty, quiet server: nothing breaks, you just get no GDScript LSP results.

Optional environment:

| Variable | Default | Meaning |
|---|---|---|
| `GODOT_LSP_PORT` | 6005 | editor LSP port |
| `GODOT_LSP_HOST` | 127.0.0.1 | editor host (keep loopback) |
| `GODOT_LSP_AUTOSTART` | off | `1` = launch a headless editor if none is running (may reimport assets / write `.uid` files) |
| `GODOT_BIN` | /Applications/Godot.app/Contents/MacOS/Godot | editor binary for autostart |

This plugin is separate from privrepomap itself: privrepomap never opens a
socket; this bridge connects only to the local Godot editor.

> Research input, December 2026. Decision: stay in Python; install via `uv tool install` (see [README](../../README.md)).

# Claude Code runtime versus plugin runtimes

Checked 5 December 2026. Scope is the Claude Code CLI / desktop harness versus user plugins, skills, hooks, MCP servers, and LSP. Two claims are kept apart: (1) the Claude Code application itself is a Bun executable, and (2) plugins must be written for Bun. Claim 1 is confirmed. Claim 2 is false for almost every extension type.

Local observation below is from the machine this note was written on (`darwin`, arm64): `~/.local/bin/claude` → `~/.local/share/claude/versions/2.1.337`, `claude --version` printed `2.1.337 (Claude Code)`.

## Is the Claude Code application written in TypeScript and executed with Bun?

### Takeaway

Confirmed: as of December 2026 the `claude` program users run is a Bun standalone executable. The Bun team (at Anthropic since the December 2025 acquisition) says Claude Code ships as a Bun executable and, later, that it is compiled with Bun. From Claude Code 2.1.181 (17 June 2026) onward that embedded Bun is the Rust port. This machine’s 2.1.337 binary (4 December 2026) reports embedded Bun 1.4.6. “The application source is TypeScript” is not an Anthropic quote; what is confirmed is a compiled JavaScript payload inside a Bun binary, not a Node process.

### Cited Findings

- 2 December 2025, Jarred Sumner, Bun founder, announcement of the acquisition: “Claude Code ships as a Bun executable to millions of users. If Bun breaks, Claude Code breaks.” Same post: “Bun's single-file executables turned out to be perfect for distributing CLI tools. You can compile any JavaScript project into a self-contained binary—runs anywhere, even if the user doesn't have Bun or Node installed.” And: “Claude Code, FactoryAI, OpenCode, and others are all built with Bun.” — [Bun is joining Anthropic](https://bun.com/blog/bun-joins-anthropic)
- 3 December 2025, Anthropic news post: Anthropic is acquiring Bun “to further accelerate Claude Code.” “Bun has been key in helping scale its infrastructure” since general availability in May 2025, and “it directly drove the recent launch of Claude Code’s native installer.” The post does not itself say “the CLI is a Bun binary” or name TypeScript as Claude Code’s source language. It does say Bun remains “the runtime, bundler, package manager, and test runner of choice for JavaScript and TypeScript developers.” — [Anthropic acquires Bun](https://www.anthropic.com/news/anthropic-acquires-bun-as-claude-code-reaches-usd1b-milestone)
- 8 July 2026, Jarred Sumner, now writing as an Anthropic employee (the post discloses the December 2025 acquisition): “Claude Code v2.1.181 (released June 17th) and later use the Rust port of Bun. Startup got 10% faster on Linux but otherwise, barely anyone noticed.” Bun had been Zig; this post is the Rust rewrite. — [Rewriting Bun in Rust](https://bun.com/blog/bun-in-rust)
- 20 August 2026, Bun 1.4 release notes: “Bun is now written in Rust - and this is the first release (though Claude Code has been using Bun's Rust port for months now…).” Same post, about a GC change: “For Claude Code, a large long-running application built on Bun, production CPU usage dropped by 2×: p99 from 24% to 10%, p50 from 5.8% to 2.5%.” — [Bun 1.4](https://bun.com/blog/bun-v1.4)
- 4 September 2026, Bun 1.4.1 release notes, the most direct “compiled with” sentence found: “We added fast paths to Bun's module loader for executables built with `bun build --compile`. Claude Code is compiled with Bun. Its time to the input box dropped 20%, from 397 ms to 318 ms.” Same section: a bytecode-size change “made Claude Code's install 45% smaller, from 376 MB to 207 MB.” — [Bun v1.4.1](https://bun.com/blog/bun-v1.4.1)
- Official install docs, current as fetched 5 December 2026: the npm package “downloads a native binary that doesn't use your Node.js at runtime” and “The installed `claude` binary does not itself invoke Node.” They describe that binary as the same one the standalone installer uses. They do not use the word Bun on the setup page. Crash troubleshooting does: a crash report can include `panic(main thread): Bus error at address` and `oh no: Bun has crashed. This indicates a bug in Bun, not your code.` — [Advanced setup](https://code.claude.com/docs/en/setup); [Troubleshoot installation](https://code.claude.com/docs/en/troubleshoot-install)
- Official changelog language, version 2.1.251, 28 August 2026: “Improved install size: the native binary is about 5 MB smaller.” The fetched changelog page (5 December 2026) also uses “native binary” for the npm auto-updater path. — [Claude Code changelog](https://code.claude.com/docs/en/changelog)
- GitHub issue, opened 2 May 2026, still updated 5 December 2026: from Claude Code 2.1.113 the npm package’s `bin` changed from `cli.js` to a native binary. A comment quotes the 2.1.113 changelog as “Changed the CLI to spawn a native Claude Code binary (via a per-platform optional dependency) instead of bundled JavaScript,” and says 2.1.112 was the last release whose bin was `cli.js` with a Node shebang. Crash logs in that issue and in #51976 print `Bun v1.3.13` / `Bun v1.3.14` with `Features: jsc … standalone_executable claude_code`. This is user-reported evidence quoting a changelog line; the live changelog page fetched on 5 December 2026 was inspected back through 2.1.251 (28 August 2026) and that older 2.1.113 entry was not in the fetched text. — [issue #55520](https://github.com/anthropics/claude-code/issues/55520); [issue #51976](https://github.com/anthropics/claude-code/issues/51976)
- 19 July 2026, Simon Willison, inspecting his own install: `strings` showed `Bun v1.4.0 (macOS arm64)` and Rust source paths such as `src/bundler/bundle_v2.rs`. `BUN_OPTIONS=--preload=… claude --version` printed embedded Bun `1.4.0`. He treats Jarred’s June/July claim as confirmed on a real install. Public Bun tags at that date were still 1.3.x; 1.4.0 was not yet a tagged release. — [Claude Code uses Bun written in Rust now](https://simonwillison.net/2026/jul/19/claude-code-in-bun-in-rust/)
- 31 August 2026, independent ELF teardown of Claude Code 2.1.251 on Linux x64 (214,326,616 bytes): a `.bun` section, the trailer `\n---- Bun! ----\n`, 1,971 embedded modules with entry `/$bunfs/root/src/entrypoints/cli.js`, mostly JavaScriptCore bytecode, no Node and no `node_modules` on disk. The author matches the file hash to `@anthropic-ai/claude-code-linux-x64@2.1.251`. He explicitly labels `bun build --compile` as his inference, not a sentence he found in an Anthropic doc. (The 4 September Bun 1.4.1 post, four days later, does say Claude Code is compiled with `bun build --compile`.) Embedded self-version string in that August binary was `bun-v1.4.1`, a canary, not a public tag. — [The runtime living inside your Claude Code binary](https://www.jpkc.com/db/en/blog/bun-anthropic-claude-code/)
- Local binary, 5 December 2026, Claude Code 2.1.337, Mach-O arm64, 412,399,232 bytes, file mtime 4 December 2026 (matches the changelog date for 2.1.337). Byte scan found `---- Bun! ----` (twice), `standalone_executable`, the feature token `claude_code`, `JavaScriptCore`, `/$bunfs/`, Rust path strings including `src/runtime/typescript_front.rs` and `src/runtime/scheduler/multi_thread/mod.rs` (`mod.rs` appears 60 times), and the URL `https://github.com/oven-sh/bun/releases/download/bun-v1.4.6/bun-darwin-aarch64.zip`. Running `BUN_OPTIONS=--preload=<file that prints Bun.version> claude --version` printed `embedded bun: 1.4.6` and then `2.1.337 (Claude Code)`. `BUN_BE_BUN=1 claude --version` still printed only `2.1.337 (Claude Code)`. The binary contains the string `BUN_BE_BUN is set, but this executable doesn't include`, so the usual Bun “be the bun CLI” switch looks compiled out or inert; setting the variable did not turn this binary into the `bun` CLI.

### Inferences

- “Claude Code harness is Bun” is correct for the application: one native executable, Bun’s JavaScriptCore runtime, Claude Code’s own JavaScript bundled inside it (`$bunfs`), produced as a Bun compiled executable. Users do not install Bun or Node to run `claude`.
- The embedded Bun version moves ahead of public Bun tags and has moved over 2026: crash logs in May showed Bun 1.3.13/1.3.14; Willison in July saw 1.4.0; the August teardown saw a 1.4.1 canary string; this 4 December 2026 binary reports 1.4.6. Treat any specific Bun version as tied to a Claude Code build, not as a stable public Bun release.
- Before the 2.1.113 cut (evidence: May 2026 GitHub issues), npm installs ran bundled JavaScript on the user’s Node (`cli.js`). That path is gone. Anthropic’s own December 2025 post ties the native installer to the Bun collaboration, which fits “native binary” arriving as the Bun executable, but the press release does not spell out the compile step. The compile step is stated later by the Bun team (4 September 2026).
- Calling the Claude Code *application source* “TypeScript” is one step past the sources. Primary sources say JavaScript project / compiled with Bun / `cli.js` entrypoint inside the bundle. TypeScript is confirmed for *mods* (below) and for the Agent SDK’s TypeScript package, not as a published statement of the closed-source CLI’s language. The `.rs` strings in the binary are Bun’s runtime, not Claude Code’s product code.

### Gaps

- Anthropic has not published the Claude Code application source. No official sentence of the form “Claude Code is written in TypeScript” was found. The closest primary lines are Sumner’s “JavaScript project” / “built with Bun” (2 December 2025) and “Claude Code is compiled with Bun” (4 September 2026).
- The 2.1.113 changelog sentence is quoted by a GitHub comment, not re-read from `CHANGELOG.md` in this pass. The public changelog fetch did not include versions that old.
- The Claude Desktop app bundle was not opened. Docs say Desktop and the VS Code extension bundle their own Claude Code CLI. Whether that copy is the same Bun executable is very likely and not separately verified here.
- `core::panicking` / `std::rt::lang_start` were not present as plain strings in 2.1.337 (counts were 0). Rust is evidenced by `.rs` path strings plus Sumner’s production claim, not by unstripped Rust symbols.

## How is Claude Code distributed, and what does `claude` execute?

### Takeaway

The recommended install is a native installer that drops a single platform binary. npm installs that same binary through a per-platform optional dependency. `claude` is that Mach-O/ELF/PE executable. It does not launch system Node. Node is only involved if you use npm’s postinstall to place the binary, or the fallback wrapper `cli-wrapper.cjs` when postinstall did not run.

### Cited Findings

- Recommended install, official setup page: native install via `curl -fsSL https://claude.ai/install.sh | bash` (macOS, Linux, WSL), with Windows installers alongside. “On macOS and Linux, the native installer manages the launcher at `~/.local/bin/claude` as a symlink into `~/.local/share/claude/versions/`.” That matches this machine: the symlink points at `versions/2.1.337`. — [Advanced setup](https://code.claude.com/docs/en/setup)
- npm path, same page: `npm install -g @anthropic-ai/claude-code@latest`. “The npm package requires Node.js 22 or later” to install. “The installed `claude` still runs, since the package downloads a native binary that doesn't use your Node.js at runtime.” “The npm package installs the same native binary as the standalone installer. npm pulls the binary in through a per-platform optional dependency such as `@anthropic-ai/claude-code-darwin-arm64`, and a postinstall step links it into place. The installed `claude` binary does not itself invoke Node.” Platforms listed: `darwin-arm64`, `darwin-x64`, `linux-x64`, `linux-arm64`, `linux-x64-musl`, `linux-arm64-musl`, `win32-x64`, `win32-arm64`. — [Advanced setup](https://code.claude.com/docs/en/setup)
- If optional dependencies or postinstall are skipped, `claude` is a placeholder that prints `Error: claude native binary not installed.` There is “no JavaScript fallback.” `node node_modules/@anthropic-ai/claude-code/cli-wrapper.cjs` can spawn the already-downloaded native binary, “at the cost of an extra Node process on each start.” That wrapper is a launcher, not the app. — [Troubleshoot installation](https://code.claude.com/docs/en/troubleshoot-install)
- npm registry, fetched via search 5 December 2026: `@anthropic-ai/claude-code` version 2.1.337, “Published a day ago.” — [npm package](https://www.npmjs.com/package/@anthropic-ai/claude-code)
- Releases publish a signed `manifest.json` of SHA256 checksums for every platform binary. — [Advanced setup](https://code.claude.com/docs/en/setup)
- The TypeScript Agent SDK (`@anthropic-ai/claude-agent-sdk`) likewise “bundles a native Claude Code binary” as an optional dependency. Docs for compiling an SDK app with `bun build --compile` say `require.resolve` does not work inside the compiled executable’s `$bunfs` virtual filesystem, and document `extractFromBunfs()` (SDK v0.3.144+) to copy that CLI binary out to a real path. That is the SDK embedding the Claude Code binary, not a requirement that plugins use Bun. — [Agent SDK reference, TypeScript](https://code.claude.com/docs/en/agent-sdk/typescript)
- May 2026 issues: npm used to be the documented way to stay on Node (`cli.js`) for CPUs without AVX. From 2.1.113 that workaround is gone; the binary is Bun and can crash with `CPU lacks AVX support` / `oh no: Bun has crashed` even on Bun’s “baseline” build. — [issue #55520](https://github.com/anthropics/claude-code/issues/55520); [issue #33153](https://github.com/anthropics/claude-code/issues/33153)

### Inferences

- What `claude` executes is the Bun standalone binary. On a native install there is no Node parent. On a successful npm install there is also no Node parent after postinstall has linked the binary. Node appears only as the installer or as the optional `cli-wrapper.cjs` fallback.
- Distribution is “one binary per platform,” not “a bundled Node runtime plus `node_modules`.” The hundreds of megabytes are the binary itself (Bun + JavaScriptCore + the embedded app). This 2.1.337 arm64 binary is about 393 MB, larger than the 207 MB figure in the 4 September 2026 Bun post, so install size has moved since that optimization note.

### Gaps

- `install.sh` was not downloaded or read in this pass. The docs’ description of the symlink layout was checked against this machine’s filesystem, not against the script source.
- Homebrew / apt / dnf / apk / winget are mentioned in troubleshooting and changelog lines (package managers verify signatures; `claude update` behavior differs). Exact package contents were not unpacked.
- No Anthropic doc was found that says “do not install Bun.” The practical fact is that the binary is self-contained. A separate `bun` on `PATH` is not what `claude` runs.

## What is the late-2026 plugin model, and which pieces must be JavaScript?

### Takeaway

A plugin is a directory of components, not a Bun package. Skills are Markdown. Settings hooks, monitors, `bin/` tools, MCP servers, and LSP servers are external programs in any language. The only component that must be JavaScript or TypeScript is a mod (a hooks module). Claude Code loads that file inside its own process. The author does not install Node or Bun to write one.

### Cited Findings

- A plugin is “a directory of skills, agents, hooks, MCP servers, or other components,” usually with `.claude-plugin/plugin.json`. Skills, subagents, hooks, and MCP servers also work alone, without a plugin wrapper (`~/.claude/skills/`, settings, `.mcp.json`). — [Plugins overview](https://code.claude.com/docs/en/plugins/overview)
- Skills: a `SKILL.md` file Claude loads when the description matches, or that the user runs as `/plugin:name`. The documented example is Markdown instructions, not code. Commands (`commands/*.md`) are the older single-file form; docs say to write new ones as skills. — [Plugin components](https://code.claude.com/docs/en/plugins/components)
- Settings hooks (`hooks/hooks.json` or `settings.json`): “a shell command, an HTTP request, an MCP tool call, a prompt to a model, or a subagent.” The documented command example runs `"${CLAUDE_PLUGIN_ROOT}/scripts/format.sh"`. With no `args`, `command` runs through a shell. With `args`, each element is an argv entry and there is no shell. — [Plugin components](https://code.claude.com/docs/en/plugins/components)
- Mods are the in-process exception. Official comparison table, fetched 5 December 2026:

  | | Mod | Settings hook | Skill | MCP server |
  | --- | --- | --- | --- | --- |
  | What it is | Functions in a plugin that Claude Code calls in its own process | A shell command, HTTP request, or prompt | A `SKILL.md` file of instructions | An external process or service that gives Claude tools |
  | What you write | JavaScript or TypeScript | A script and a settings entry | Markdown | A server in any language |

  “Settings hooks, skills, status lines, and MCP servers work from outside Claude Code: each one runs a script, or gives Claude text or tools. A mod runs inside Claude Code.” “Claude Code's existing hooks also run on events, as a shell command, HTTP request, or prompt… A mod's handlers are functions that run inside Claude Code instead.” — [Mods overview](https://code.claude.com/docs/en/plugins/mods/overview)
- Creating a mod: “You don't need Node.js, a bundler, or a build step, because Claude Code loads `.js` and `.ts` files directly.” A mod is a plugin whose `hooks/hooks.json` lists `"modules": ["./register.js"]`. The module exports `register(on)`. Accepted extensions, from the mods reference snippet in search results: `.js`, `.mjs`, `.cjs`, `.jsx`, `.ts`, `.mts`, `.cts`, `.tsx`, as an ES module. Mods need Claude Code v2.1.287+ in the terminal (v2.1.286+ in the Desktop Code tab). — [Create a mod](https://code.claude.com/docs/en/plugins/mods/create); [Mods overview](https://code.claude.com/docs/en/plugins/mods/overview)
- MCP: local servers are stdio processes Claude Code spawns. Docs show `npx -y …`, `python server.py --port 8080`, and “an `npx`, `uvx`, or binary command.” `CLAUDE_PROJECT_DIR` is set on the child; the doc gives both `process.env.CLAUDE_PROJECT_DIR` (Node) and `os.environ["CLAUDE_PROJECT_DIR"]` (Python). Remote servers are `http` / `sse` / `ws` URLs, not a local runtime at all. Plugin `.mcp.json` uses the same shape; `${CLAUDE_PLUGIN_ROOT}` is substituted into `command`, `args`, and `env`. — [Connect Claude Code to tools via MCP](https://code.claude.com/docs/en/mcp); [Plugin components](https://code.claude.com/docs/en/plugins/components)
- LSP: `.lsp.json` maps a server name to `command` plus `args`. The example command is `gopls`. “Your plugin configures the connection but doesn't install the server binary.” Claude Code starts `command` from `PATH`. Official code-intelligence plugins expect separate binaries: `clangd`, `csharp-ls`, `gopls`, `jdtls`, `kotlin-lsp`, `pyright-langserver`, and others. They are not JavaScript. — [Plugin components](https://code.claude.com/docs/en/plugins/components); [Code intelligence plugins](https://code.claude.com/docs/en/plugins/code-intelligence)
- `bin/` at the plugin root is placed on the Bash tool’s `PATH` while the plugin is enabled, after the user’s own `PATH`. The documented example is an executable script named `hello-plugin`. Any executable the OS can run fits. Monitors (`monitors/monitors.json`) are shell commands kept running for the session. — [Plugin components](https://code.claude.com/docs/en/plugins/components)
- A plugin may *optionally* ship Node dependencies. Docs show a `SessionStart` hook that runs `npm install` into `${CLAUDE_PLUGIN_DATA}` when `package.json` changes, then an MCP server can set `NODE_PATH` to that `node_modules`. The 4 December 2026 changelog (2.1.337) mentions a bugfix when “a plugin's npm or bun packages could not be installed.” That is support for plugins that choose npm or Bun packages, not a requirement that every plugin is a Bun project. — [Plugin components](https://code.claude.com/docs/en/plugins/components); [changelog 2.1.337](https://code.claude.com/docs/en/changelog)
- Plugin troubleshooting: a hook that prints `/bin/sh: node: command not found` is fixed by installing Node or putting it on `PATH`. Language servers fail separately when their binary is missing from `PATH`. Those messages only make sense if the host is spawning whatever the plugin named, and that program’s runtime is the user’s responsibility. — [Troubleshoot plugins](https://code.claude.com/docs/en/plugins/troubleshooting)

### Inferences

- Late 2026, “plugin” is a package format. The host process is Bun. Extension code is not, except mods, which are JS/TS evaluated by that same embedded runtime. A shell script, a Python CLI, or a Go/Rust binary speaking stdio is a normal plugin or MCP server. The host launches it; it does not load it as a Bun module.
- Skills do not execute. They are instructions. If a skill tells the model to run `python` or a binary, that happens later through the Bash tool, same as any other command, with `bin/` on `PATH`.
- Someone who only wants hooks, skills, and an MCP server never writes JavaScript and never installs Bun.

### Gaps

- The mods reference page was not fully read; the extension list (`.js` through `.tsx`) comes from the search snippet for that page, consistent with the create-a-mod tutorial’s “loads `.js` and `.ts` files directly.”
- No measurement was made of how a `.ts` mod is transpiled (embedded Bun’s TypeScript loader is the obvious mechanism, and it was not confirmed with a sample mod in this pass).
- Desktop vs CLI plugin loading has caveats the overview table already states (WSL sessions in Desktop do not load plugins; cloud sessions do not start plugin language servers). Those were not re-tested.

## Does a plugin author need Bun installed?

### Takeaway

No. Bun is the host’s runtime, already inside `claude`. A plugin author needs Bun on their machine only if they choose to build a Bun program as the plugin’s MCP server, hook, or `bin/` tool. Shell, Python, Go, and Rust are all launched as child processes. A mod author writes JS or TS and does not need a local Node or Bun install for Claude Code to load it.

### Cited Findings

- “You don't need Node.js, a bundler, or a build step, because Claude Code loads `.js` and `.ts` files directly.” — [Create a mod](https://code.claude.com/docs/en/plugins/mods/create)
- MCP column in the official comparison: “A server in any language,” and it is “an external process or service.” — [Mods overview](https://code.claude.com/docs/en/plugins/mods/overview)
- Hook example is `scripts/format.sh`. MCP add examples include `python server.py`. LSP example is `gopls`. `bin/` is “an executable script.” — [Plugin components](https://code.claude.com/docs/en/plugins/components); [MCP](https://code.claude.com/docs/en/mcp)
- The user’s `claude` does not require a `bun` binary on `PATH`. This machine runs 2.1.337 from `~/.local/share/claude/versions/2.1.337` with no Node parent (see the distribution section). Embedded Bun was observed only by preloading into that binary (`embedded bun: 1.4.6`).

### Inferences

- Installing Bun is an author choice for a Bun-based helper, the same way installing Node is a choice for a Node MCP server. The host does not impose it.
- End users of a plugin need whatever that plugin’s `command` expects (`python`, `node`, `uvx`, `gopls`, or nothing, for a static binary or a shell script). They do not need Bun merely because Claude Code is Bun.

### Gaps

- Not tested here: loading a `.ts` mod on 2.1.337 with no `bun` and no `node` on `PATH`. The docs say that works. It was not executed in this pass.
- Not tested: a Python or Go stdio MCP server launched by this `claude`. The docs’ command examples are the evidence.

## What has Anthropic said about the recommended language for plugins or MCP servers?

### Takeaway

Anthropic’s Claude Code docs do not recommend one language. They assign languages by component: Markdown for skills, any script for settings hooks, JavaScript or TypeScript for mods, any language for MCP servers. The MCP project’s own SDK list (spec revision dated 2026-07-28) treats TypeScript, Python, C#, Go, Rust, and Ruby as Tier 1, with no single winner. Bun is recommended nowhere as the plugin language. Bun is the infrastructure of the Claude Code product.

### Cited Findings

- Component-to-language table quoted above, including “A server in any language.” — [Mods overview](https://code.claude.com/docs/en/plugins/mods/overview)
- MCP docs on code.claude.com demonstrate Node (`npx`), Python (`python server.py`), and `uvx` side by side, plus raw binaries. — [Connect Claude Code to tools via MCP](https://code.claude.com/docs/en/mcp)
- Model Context Protocol SDK page (docs path includes `2026-07-28`): Tier 1 SDKs are TypeScript, Python, C#, Go, Rust, and Ruby. Tier 2 Java. Tier 3 Swift, PHP, Kotlin. “Each SDK follows the idioms and best practices of its language.” — [MCP SDKs](https://modelcontextprotocol.io/docs/2026-07-28/sdk)
- Official TypeScript SDK docs: “this SDK is its TypeScript implementation, on Node.js, Bun, and Deno.” The first-server tutorial says “You need Node.js 20 or later and nothing else” and runs the server with `npx tsx`. Bun is a supported runtime for that SDK, not a requirement. — [MCP TypeScript SDK](https://ts.sdk.modelcontextprotocol.io/v2/); [Build your first server](https://ts.sdk.modelcontextprotocol.io/v2/get-started/first-server)
- Official Python SDK: Python 3.11+, stdio / Streamable HTTP / SSE, quickstart via `uv`. Example servers page shows TypeScript reference servers via `npx` and Python ones via `uvx` or `pip`. — [MCP Python SDK](https://py.sdk.modelcontextprotocol.io/); [Example servers](https://modelcontextprotocol.io/examples)
- Anthropic corporate post (3 December 2025) and Bun posts (2 December 2025, 8 July 2026, 20 August 2026, 4 September 2026) talk about Bun as how Claude Code itself is built and shipped. None of those posts say plugin authors should use Bun. — sources linked in the first section.

### Inferences

- If the question is “what should a privrepomap-style plugin be written in,” Anthropic’s docs allow a shell script, a Python CLI, or a compiled binary on stdio. JavaScript is required only for a mod that wants to run inside the UI process. Matching the host runtime is not the integration contract. The contract is Markdown, JSON config, argv, and stdio (or HTTP for remote MCP).

### Gaps

- No Anthropic engineering post was found that ranks plugin languages (“prefer Python” / “prefer TypeScript”) beyond the component table and the multi-language MCP SDK tiers.
- The MCP SDK tier page is the protocol project (modelcontextprotocol.io), not a Claude Code product doc. It is the right source for “what languages have official MCP SDKs,” and it is not a Claude Code plugin style guide.

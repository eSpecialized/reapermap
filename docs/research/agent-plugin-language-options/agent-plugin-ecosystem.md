> Research input, December 2026. Decision: stay in Python; install via `uv tool install` (see [README](../../README.md)).

# Agent plugin languages and distribution formats (as of 5 December 2026)

Scope: installable client-side plugins and local MCP servers for coding-agent hosts. Cloud-only ChatGPT Sites plugins are noted only where they differ from the local contract. Every claim below has a source. Secondary compilations are labeled as such.

## For each host, what is the plugin contract, and what languages do real plugins use?

### Takeaway

The hosts that are still relevant for a local installable tool do not pick an implementation language. They launch a process (`command` plus `args`) over MCP stdio, or they load markdown `SKILL.md` files. TypeScript, Python, Go, and shell scripts all show up in real packages. Roo Code is discontinued. Aider has no documented MCP or skills support. Windsurf and consumer Gemini CLI changed identity in mid-2026; treat those two as renamed or narrowed products, not as stable plugin targets.

### Cited Findings

#### Claude Code

- A plugin is a directory of skills, agents, hooks, MCP servers, and optional other components, usually with `.claude-plugin/plugin.json`. Skills, subagents, hooks, and MCP servers also work without a plugin wrapper. — [Plugins overview](https://code.claude.com/docs/en/plugins/overview)
- Skills are `skills/<name>/SKILL.md` markdown with YAML frontmatter. Commands are an older single-file markdown format; new work is supposed to be a skill. — [Add components to a plugin](https://code.claude.com/docs/en/plugins/components)
- Hooks in `hooks/hooks.json` run a shell command, an HTTP request, an MCP tool call, a prompt, or a subagent. The documented example is `type: "command"` pointing at `${CLAUDE_PLUGIN_ROOT}/scripts/format.sh`. A separate path writes hooks as JavaScript functions inside Claude Code; a plugin that does that is called a mod (`modules` key in `hooks/hooks.json`). — [Add components to a plugin](https://code.claude.com/docs/en/plugins/components)
- Plugin MCP servers are declared in root `.mcp.json` (or inline in `plugin.json`) as a `command` plus `args`. Documented examples include `node` launching `${CLAUDE_PLUGIN_ROOT}/server.js` and a bundled executable at `${CLAUDE_PLUGIN_ROOT}/servers/db-server`. Enabling the plugin starts those processes. `claude plugin validate` checks `.mcp.json` and requires Claude Code v2.1.281 or later. — [Add components to a plugin](https://code.claude.com/docs/en/plugins/components); [Connect Claude Code to tools via MCP](https://code.claude.com/docs/en/mcp)
- `bin/` at the plugin root is prepended after the user's own `PATH` for the Bash tool (and for unsandboxed PowerShell), so a plugin can ship a CLI the agent runs by name. `claude.ai` and Cowork refuse to install a plugin that has a top-level `bin/` directory. — [Add components to a plugin](https://code.claude.com/docs/en/plugins/components)
- LSP servers are a separate `.lsp.json` contract: Claude starts `command` by name from the user's `PATH`. — [Add components to a plugin](https://code.claude.com/docs/en/plugins/components)
- A marketplace is a git repo or directory with `.claude-plugin/marketplace.json`, not a hosted compiler or store. Official marketplace repo is `anthropics/claude-plugins-official` (name `claude-plugins-official`); community is `anthropics/claude-plugins-community` (name `claude-community`). Install is `/plugin install <plugin>@<marketplace>` or `claude plugin install`. — [Plugins overview](https://code.claude.com/docs/en/plugins/overview); [Anthropic's marketplaces](https://code.claude.com/docs/en/plugins/anthropic-marketplaces)
- Skills over MCP are in public beta and require Claude Code v2.1.331 or later. — [Connect Claude Code to tools via MCP](https://code.claude.com/docs/en/mcp)

#### Cursor

- Plugins package rules (`.mdc`), skills, agents, commands, MCP servers, and hooks. Cursor supports both its own format (`.cursor-plugin/plugin.json`, which adds rules, agents, commands, hooks, and variables) and the Agent Plugins open standard (root `plugin.json`, skills and MCP servers). — [Plugins](https://cursor.com/docs/plugins)
- Plugins shipped in Cursor 2.5 on 17 February 2026. Marketplace install is `/add-plugin` or Customize. Initial partners named in the changelog: Amplitude, AWS, Figma, Linear, Stripe. Distribution is Git repositories, manually reviewed before listing. Community listings are at cursor.directory, separate from the official marketplace. — [Plugins, Sandbox Access Controls, and Async Subagents](https://cursor.com/changelog/2-5); [Plugins](https://cursor.com/docs/plugins)
- MCP servers may be written in any language that can print to stdout or serve an HTTP endpoint. Official docs explicitly name Python and JavaScript, and show both `npx -y mcp-server` and `python mcp-server.py` as stdio configs, plus a remote `url`. — [Model Context Protocol (MCP)](https://cursor.com/docs/mcp)
- The Context7 Cursor plugin bundles a remote OAuth MCP server (`https://mcp.context7.com/mcp/oauth`), a rule, a skill, and an agent. Local development copies the plugin to `~/.cursor/plugins/local`. Marketplace install takes precedence over a local copy of the same name. — [Context7 Cursor plugin README](https://github.com/upstash/context7/blob/HEAD/plugins/cursor/context7/README.md)

#### OpenAI Codex (CLI and desktop) versus ChatGPT web

- Official packaging for a portable plugin is root `plugin.json` declaring the Agent Plugins schema `https://agent-plugins.org/schemas/1.0.0/plugin.schema.json`, plus optional `skills/`, root `mcp.json`, and assets. OpenAI-specific presentation, registered MCP mappings, and hooks go under `extensions.com.openai`. `.codex-plugin/plugin.json` remains a compatibility fallback. Public plugins publish once to a directory shared by ChatGPT and Codex. Local and repo marketplaces are separate. — [Package your plugin](https://developers.openai.com/plugins/build/plugins)
- ChatGPT desktop reads marketplace files from `$REPO_ROOT/.agents/plugins/marketplace.json`, legacy `$REPO_ROOT/.claude-plugin/marketplace.json`, and `~/.agents/plugins/marketplace.json`. Installed copies land in `~/.codex/plugins/cache/$MARKETPLACE_NAME/$PLUGIN_NAME/$VERSION/`. — [Package your plugin](https://developers.openai.com/plugins/build/plugins)
- Lifecycle hooks are supported only for plugins installed manually in Codex desktop. Plugins that contain lifecycle hooks are not eligible for the public directory path described on that page. Installing a plugin does not trust its hooks; the user must review them. — [Package your plugin](https://developers.openai.com/plugins/build/plugins)
- Local Codex hosts (ChatGPT desktop app, Codex CLI, and the IDE extension) share MCP configuration and support stdio servers started by a command, environment variables, Streamable HTTP, bearer tokens, and OAuth. Documented CLI add for a local server: `codex mcp add context7 -- npx -y @upstash/context7-mcp`. ChatGPT web uses remote MCP tools through plugins. — [Model Context Protocol](https://learn.chatgpt.com/docs/extend/mcp.md)
- A third-party guide updated 28 October 2026 says plugins work in Codex CLI (`/plugins`, `codex plugin add`) and in Codex inside the ChatGPT desktop app, and do not work in the Codex IDE extension. It also says some plugins are desktop-only. Treat the IDE-extension exclusion as secondary until checked against an OpenAI page; the same guide's description of skills-plus-MCP packaging matches the official packaging doc. — [Codex Plugins guide](https://codexskills.dev/guides/codex-plugins/); contradicted in scope by [Package your plugin](https://developers.openai.com/plugins/build/plugins), which does not state the IDE-extension exclusion
- The same secondary guide says plugin MCP servers "start from the plugin, so you do not write a command for them." The official packaging page says `mcp.json` configures bundled MCP servers, and the Agent Plugins spec requires a `command` for stdio. The secondary sentence is not a safe description of the wire contract. — [Codex Plugins guide](https://codexskills.dev/guides/codex-plugins/); [Package your plugin](https://developers.openai.com/plugins/build/plugins); [Agent Plugins specification](https://agent-plugin.org/en/specification)

#### GitHub Copilot and Copilot CLI

- Plugins exist on VS Code (Customize), Copilot CLI (registered marketplace), the GitHub Copilot app (Customize), and Copilot cloud (repository settings). A plugin may contain components that only work on one surface. The built-in marketplace is awesome-copilot. A marketplace is a `marketplace.json` in a Git repo, another git host, or a local directory. — [Plugins for GitHub Copilot](https://docs.github.com/en/copilot/concepts/customizations/plugins)
- Agent Plugins 1.0 is the recommended new format: root `plugin.json` with the canonical schema, `skills/`, root `mcp.json`. Copilot-only pieces (agents, commands, rules, hooks, `lsp.json`) live under `com.github.copilot/` so other clients ignore them. A legacy Copilot CLI format remains for configurable component paths and uses `.mcp.json` rather than `mcp.json`. — [Plugins for GitHub Copilot](https://docs.github.com/en/copilot/concepts/customizations/plugins)
- Choosing a customization: a repeatable workflow is an agent skill; access to an external service is an MCP server; a lifecycle command is a hook; session-aware tools or slash commands implemented in JavaScript are a Copilot CLI extension; a bundle of those is a plugin. JavaScript is required only for that CLI extension type, not for MCP. — [Extensions for GitHub Copilot](https://docs.github.com/en/copilot/concepts/customizations/extensions)
- Agent skills are `SKILL.md` plus optional scripts. Copilot reads project skills from `.github/skills`, `.claude/skills`, or `.agents/skills`, and personal skills from `~/.copilot/skills` or `~/.agents/skills`. Documented surfaces for skills include the Copilot app, Copilot CLI, cloud agent, code review, and agent mode in VS Code, Visual Studio, and JetBrains. — [Adding agent skills for GitHub Copilot](https://docs.github.com/en/copilot/how-tos/copilot-on-github/customize-copilot/customize-cloud-agent/add-skills); [Comparing Copilot customization features](https://docs.github.com/en/copilot/concepts/customizations/comparing-customizations)
- MCP is documented for the Copilot app, Copilot CLI, cloud agent, code review, VS Code, Visual Studio, JetBrains, Xcode, and Eclipse, with per-surface config differences. Enterprise/org MCP policy is disabled by default. — [Comparing Copilot customization features](https://docs.github.com/en/copilot/concepts/customizations/comparing-customizations); [Enhancing GitHub Copilot agent mode with MCP](https://docs.github.com/en/copilot/tutorials/enhance-agent-mode-with-mcp)

#### OpenCode

- Local MCP is a stdio process. Config is `mcp.servers.<name>` in `opencode.json` (V2 does not put server names directly under `mcp`). `type: "local"` takes `command` as an array, for example `["npx", "-y", "@modelcontextprotocol/server-everything"]`. CLI form: `opencode mcp add everything -- npx -y @modelcontextprotocol/server-everything`. Remote is Streamable HTTP (`type: "remote"`, absolute `url`). — [OpenCode MCP servers](https://opencode.ai/docs/mcp-servers/)
- Default protocol behavior probes for the 2026-07-28 revision (`server/discover`) and falls back to the classic `initialize` handshake. `protocol` may be `auto`, `legacy`, or `2026-07-28`. — [OpenCode MCP servers](https://opencode.ai/docs/mcp-servers/)
- A secondary survey dated 28 November 2026 lists OpenCode (`anomalyco/opencode`) as an active TypeScript CLI and desktop app. That is the host's language, not a plugin-language requirement. — [Open Source AI Coding Assistant Guide (2026)](https://www.su8.codes/blog/open-source-ai-coding-assistants)

#### Cline

- Official docs: local stdio servers use `command` plus `args`; remote servers use a URL with Streamable HTTP (recommended) or legacy SSE. CLI config path is `~/.cline/data/settings/cline_mcp_settings.json` (override `CLINE_MCP_SETTINGS_PATH`). IDE extensions edit the same JSON from the MCP Servers panel. — [Cline MCP overview](https://docs.cline.bot/mcp/mcp-overview)
- A secondary survey dated 28 November 2026 lists Cline (`cline/cline`) as an active TypeScript project (VS Code, CLI, desktop, SDK). JetBrains plugins are noted as not open-sourced. — [Open Source AI Coding Assistant Guide (2026)](https://www.su8.codes/blog/open-source-ai-coding-assistants)

#### Continue

- Official docs still describe adding MCP servers under `mcpServers`, usable only in agent mode. — [How to Set Up MCP in Continue](https://docs.continue.dev/customize/deep-dives/mcp)
- Maintenance is disputed across secondary sources and should not be treated as a healthy primary target. A matrix checked 1 November 2026 says no release since 2.0.0 (19 June 2026) and only documentation commits on main since July 2026, repo not archived, and that skills are not documented (source reads `.continue/skills/` and `.claude/skills/`). A 28 November 2026 survey calls the README read-only and the project unmaintained. A 23 November 2026 survey says Continue was acquired by Cursor and the open-source code remains available, and that MCP is documented while Agent Skills were not found in the docs. — [Sigil agents matrix](https://github.com/dgesteves/sigil/blob/main/docs/AGENTS-MATRIX.md); [SU8 guide](https://www.su8.codes/blog/open-source-ai-coding-assistants); [AgentSidekick, 23 Nov 2026](https://www.agentsidekick.dev/blog/coding-agents-mcp-agent-skills-2026/)

#### Aider

- Aider remains a Python CLI (`Aider-AI/aider`). A 28 November 2026 survey says the last push it observed was 22 May 2026 and that the repo was unarchived. — [SU8 guide](https://www.su8.codes/blog/open-source-ai-coding-assistants)
- Official documentation, as checked by two independent secondary reviews on 1 November 2026 and 21 November 2026, does not document MCP or Agent Skills. Conventions are files named with `read:` in `.aider.conf.yml` or `--read`. The only command hooks those reviews found are `--lint-cmd` and `--test-cmd`. — [Sigil agents matrix](https://github.com/dgesteves/sigil/blob/main/docs/AGENTS-MATRIX.md); [AgentSidekick](https://www.agentsidekick.dev/blog/coding-agents-mcp-agent-skills-2026/)
- GitHub issue [#3314](https://github.com/Aider-AI/aider/issues/3314) requesting MCP was still receiving comments as of 22 October 2026. Community PR [#3937](https://github.com/Aider-AI/aider/pull/3937) (stdio only, via LiteLLM and the Python MCP SDK, config shaped like Claude/Cursor `mcpServers`) is closed. This research did not confirm that the PR was merged into a release. Do not treat Aider as an MCP host.

#### Gemini CLI and Antigravity

- Not re-fetched from `google-gemini/gemini-cli` in this pass. Secondary sources agree on a June 2026 split and disagree only in emphasis. A 28 November 2026 survey says the Gemini CLI README limits the repo to enterprise Gemini Code Assist, paid API keys, and Vertex, and says free individual tiers and Google AI Pro/Ultra moved to Antigravity CLI on 18 June 2026. The same survey says enterprise Gemini CLI still configures MCP in `~/.gemini/settings.json`. — [SU8 guide](https://www.su8.codes/blog/open-source-ai-coding-assistants)
- A matrix checked 1 November 2026 says Gemini CLI loads `mcpServers` in `.gemini/settings.json` or `~/.gemini/settings.json` with `command`, SSE `url`, or streamable `httpUrl`, and loads skills from `.gemini/skills/` or `.agents/skills/`. Hooks live in the same settings file (`BeforeTool`, `AfterTool`, `BeforeAgent`). — [Sigil agents matrix](https://github.com/dgesteves/sigil/blob/main/docs/AGENTS-MATRIX.md)
- A 21 November 2026 survey lists both Gemini CLI and Google Antigravity as documenting MCP and Agent Skills. — [AgentSidekick](https://www.agentsidekick.dev/blog/coding-agents-mcp-agent-skills-2026/)
- The GitHub MCP server README still links a Gemini CLI install guide, so the product name is still used by at least one first-party MCP server. — [github-mcp-server README](https://github.com/github/github-mcp-server/blob/main/README.md)

#### Windsurf / Devin Desktop

- Not re-fetched from Cognition's own changelog in this pass. A matrix checked 1 November 2026 says Windsurf became Devin Desktop on 2 June 2026, Devin Local replaced Cascade as the default, Cascade was to stay available through July 2026, and Devin Desktop still imports `.windsurf/rules/` and `.windsurf/skills/`. It records Devin MCP as `.devin/mcp_config.json` with `serverUrl` or `url`, and a legacy user file at `~/.codeium/windsurf/mcp_config.json`. Skills: `.devin/skills/`, `.agents/skills/`, legacy `.windsurf/skills/`. — [Sigil agents matrix](https://github.com/dgesteves/sigil/blob/main/docs/AGENTS-MATRIX.md)
- The GitHub MCP server README still has a Windsurf installation guide, so the old name has not disappeared from install docs. — [github-mcp-server README](https://github.com/github/github-mcp-server/blob/main/README.md)
- AgentSidekick (21 November 2026) lists "Devin Desktop (formerly Windsurf)" as documenting both MCP and Agent Skills. — [AgentSidekick](https://www.agentsidekick.dev/blog/coding-agents-mcp-agent-skills-2026/)

#### Roo Code

- Shut down. The official sunset notice says all Roo Code products (VS Code extension, Cloud, and Router) shut down on 15 May 2026, the extension repository was archived that day, and the recommended open-source alternative is Cline. The GitHub repo `RooCodeInc/Roo-Code` is archived and its disclaimer repeats the 15 May shutdown. It had documented MCP servers before shutdown. — [Roo sunset notice](https://github.com/RooCodeInc/Roo-Code-Docs/blob/main/docs/sunset.md); [RooCodeInc/Roo-Code](https://github.com/RooCodeInc/Roo-Code)

### Inferences

- A local structural repo-map tool can target one stdio command and one `SKILL.md`, and be installable on Claude Code, Cursor, Codex CLI, Codex desktop, Copilot (VS Code, CLI, and app), OpenCode, and Cline without rewriting the tool per host.
- Aider is a documentation and script target at most (a convention file the user passes with `--read`), not a plugin host.
- Roo is not a 2026 shipping target.
- Continue, consumer Gemini CLI, and the Windsurf name are poor primary targets: the contracts may still load, but the product boundary moved in 2026.
- JavaScript-in-process extensions exist only as a Copilot CLI extension type and as Claude Code "mods." They are optional extras, not the portable contract.

### Gaps

- This pass did not open the Gemini CLI README, the Antigravity CLI docs, or the Devin Desktop changelog directly. The June 2026 product changes are secondary-sourced.
- This pass did not confirm whether Aider PR 3937 merged. Closed is not merged.
- No source in this pass described a WASM plugin ABI for any of these hosts.
- Cursor marketplace review criteria were not fetched beyond "manually reviewed" and "distributed as Git repositories."

## What is the common denominator across hosts?

### Takeaway

Three portable pieces show up together in 2026: a language-agnostic MCP server launched as a local command over stdio JSON-RPC, an Agent Skills directory of `SKILL.md` files, and the Agent Plugins 1.0 package (`plugin.json` plus `skills/` plus `mcp.json`) that several hosts already load. Shell hooks are common but not portable without a per-host config file. In-process TypeScript plugins, WASM, and a required native ABI do not show up as the shared contract.

### Cited Findings

- Agent Plugins 1.0.0 is an open vendor-neutral package. Root `plugin.json` is the only portable manifest. Skills are discovered only as immediate children of `skills/` that contain `SKILL.md`, and they must follow the Agent Skills spec (`scripts/`, `references/`, `assets/` are part of that spec, not of Agent Plugins). MCP config is only root `mcp.json` with `$schema` `https://agent-plugins.org/schemas/1.0.0/mcp.schema.json`. Clients must not fetch the schema while loading a plugin. — [Agent Plugins specification](https://agent-plugin.org/en/specification); [Agent Plugins home](https://agent-plugins.org/)
- Stdio `command` is one executable token: a bare name resolved by the platform executable search, or a plugin-relative path starting with `./`. It is not a shell string, and clients must not expand placeholders inside `command`. Arguments are a separate array. A bundled executable must use the `./` form. Clients may launch `.bat` or `.cmd` on Windows but must still keep `command` as one token. `${PLUGIN_ROOT}` and `${PLUGIN_DATA}` expand in `args`, `env`, and `cwd` only. The client must inject `PLUGIN_ROOT` and `PLUGIN_DATA` into the subprocess environment. — [Agent Plugins specification](https://agent-plugin.org/en/specification)
- The same spec also allows Streamable HTTP and, optionally, legacy HTTP+SSE. A conforming client must support at least one of stdio or Streamable HTTP. — [Agent Plugins specification](https://agent-plugin.org/en/specification)
- Cursor, GitHub Copilot, and OpenAI's packaging docs all point new plugins at that schema. Copilot puts host-specific files under `com.github.copilot/`. OpenAI puts host-specific files under `extensions.com.openai` and still accepts `.claude-plugin/marketplace.json` as a legacy marketplace path. — [Cursor plugins](https://cursor.com/docs/plugins); [Copilot plugins](https://docs.github.com/en/copilot/concepts/customizations/plugins); [Package your plugin](https://developers.openai.com/plugins/build/plugins)
- Claude Code's own plugin layout is older and different (`.claude-plugin/plugin.json`, `.mcp.json`, `hooks/hooks.json`, optional `bin/`), but it loads the same two payloads: markdown skills and a stdio command. — [Add components to a plugin](https://code.claude.com/docs/en/plugins/components)
- Skill directories overlap even without a plugin. A matrix checked 1 November 2026 records `.agents/skills/` as a shared location for Codex, Cursor, Copilot, Gemini CLI, OpenCode, Windsurf/Devin, Cline, and others, and `.claude/skills/` as additionally read by Cursor, Copilot, OpenCode, and Cline. Claude Code itself, in that matrix, reads `.claude/skills/` and does not read `.agents/skills/`. — [Sigil agents matrix](https://github.com/dgesteves/sigil/blob/main/docs/AGENTS-MATRIX.md)
- Hooks are shell commands with a JSON-on-stdin protocol that several hosts copied from Claude Code, but the file path and event names differ (Claude `.claude/settings.json`, Codex `.codex/hooks.json`, Cursor `.cursor/hooks.json`, Copilot `.github/hooks/*.json` with bash and powershell fields). They are not one file you drop everywhere. — [Sigil agents matrix](https://github.com/dgesteves/sigil/blob/main/docs/AGENTS-MATRIX.md); [Claude Code plugin components](https://code.claude.com/docs/en/plugins/components)
- Official MCP SDKs, spec revision 2026-07-28, as listed on the protocol site: Tier 1 TypeScript, Python, C#, Go, Rust, Ruby; Tier 2 Java; Tier 3 Swift, PHP, Kotlin. Tier 1 means every non-experimental feature and a 100% conformance pass. The 28 July 2026 spec announcement said TypeScript, Python, Go, and C# spoke `2026-07-28` that day, with Rust in beta. A secondary page checked 28 October 2026 says Rust and Ruby had since been listed Tier 1. — [MCP SDKs](https://modelcontextprotocol.io/docs/2026-07-28/sdk); [SDK tiers](https://modelcontextprotocol.io/community/sdk-tiers); [2026-07-28 specification post](https://blog.modelcontextprotocol.io/posts/2026-07-28/); [eSEOspace SDK roundup, October 2026](https://eseospace.com/blog/mcp-official-sdks/)
- The official Python SDK v2 documents stdio, Streamable HTTP, and SSE, and requires Python 3.11 or newer. — [MCP Python SDK](https://py.sdk.modelcontextprotocol.io/)
- Reference servers maintained beside the protocol are explicitly educational, not production servers. The filesystem reference server is Node.js, published as `@modelcontextprotocol/server-filesystem`, and speaks both 2026-07-28 (`server/discover`) and the 2025-era `initialize` handshake on stdio. — [MCP servers repo](https://github.com/modelcontextprotocol/servers); [Filesystem server README](https://github.com/modelcontextprotocol/servers/blob/main/src/filesystem/README.md)

### Inferences

- The denominator for an offline repo-map tool is: one stdio executable, plus a `SKILL.md` that tells the agent when to call it. Shipping that pair inside Agent Plugins 1.0 covers Cursor, Copilot, and Codex packaging. Claude Code still wants its own `.mcp.json` and `.claude-plugin/plugin.json`, which can live beside the portable files.
- A skill can tell the agent to run a CLI (`privrepomap find`, `context`) without an MCP server at all. Copilot, Claude Code, and Codex all document scripts next to `SKILL.md`. That path avoids a long-lived process. It does not give the host a typed tool list.
- WASM is not a distribution format these hosts document. Native code shows up only as whatever binary the `command` field starts.

### Gaps

- This pass did not open the Agent Skills specification itself (agentskills.io or equivalent). Skill behavior is taken from host docs and from the Agent Plugins spec's reference to it.
- No count was found of how many marketplace plugins are TypeScript versus Python versus Go. Language mix below is from named, widely documented servers, not from a census.

## Which concrete servers are popular, what language are they, and how are they installed?

### Takeaway

The servers developers actually point hosts at are mostly not plugins in a marketplace sense. They are a command line: `npx -y` for official TypeScript reference servers and Context7, `docker run` for the official GitHub server, and `uv tool install` or `uvx` for Python servers such as Serena. The curated catalog mcpHQ tags the same pattern: official filesystem and Context7 are TypeScript, official GitHub and DBHub are Go, official Git/Fetch/Time/Semgrep are Python.

### Cited Findings

- mcpHQ's curated catalog records a language per server. Official entries it tags: Filesystem TypeScript, Everything TypeScript, Memory TypeScript, Sequential Thinking TypeScript, Fetch Python, Git Python, Time Python, Semgrep Python, GitHub MCP Server Go, DBHub Go, Context7 TypeScript, Sourcegraph Cody MCP TypeScript. A community SQLite server is tagged Python. The catalog says language, install command, and a verified date are stored when known; this pass used the generated README, not each upstream repo. — [mcpHQ/awesome-mcp-servers](https://github.com/mcphq/awesome-mcp-servers)
- Filesystem reference server: Node.js, npm package `@modelcontextprotocol/server-filesystem`, stdio, allowed directories passed as arguments. A coding-agent list gives the install line `npx -y @modelcontextprotocol/server-filesystem /path/to/allowed/dir`. — [Filesystem README](https://github.com/modelcontextprotocol/servers/blob/main/src/filesystem/README.md); [awesome-mcp-for-coding-agents](https://github.com/swarmclawai/awesome-mcp-for-coding-agents)
- Context7 (`upstash/context7`): the public repo is the MCP server source; API, parsing, and crawling are private. Current install is `npx ctx7 setup`, which needs Node.js 22.13 or newer, and can install either a CLI-plus-skill or an MCP server for Cursor, Claude, or OpenCode. Manual MCP URL is `https://mcp.context7.com/mcp` with a bearer token. Codex's own docs still show the older local form `npx -y @upstash/context7-mcp`. mcpHQ tags the server TypeScript. — [upstash/context7](https://github.com/upstash/context7); [Codex MCP docs](https://learn.chatgpt.com/docs/extend/mcp.md); [mcpHQ catalog](https://github.com/mcphq/awesome-mcp-servers)
- GitHub MCP server (`github/github/github-mcp-server`): Go module path `github.com/github/github-mcp-server/v2` (Go Report Card badge and "Using the Go module" section). The documented local install in the README is Docker: `docker run -i --rm ghcr.io/github/github-mcp-server`, including a Claude Code example `claude mcp add github ... -- docker run -i --rm ...`. The same README also documents a remote URL `https://api.githubcopilot.com/mcp/` and points at a separate native-binary OAuth flow. Install guides exist for Copilot CLI, Claude, Codex, Cursor, OpenCode, Windsurf, Gemini CLI, and Zed. — [github-mcp-server README](https://raw.githubusercontent.com/github/github-mcp-server/main/README.md)
- Serena (`oraios/serena`): local MCP server for symbol search, references, and edits, with an LSP backend by default. The only documented prerequisite is uv. Install is `uv tool install -p 3.13 serena-agent`, then `serena init`, then a client launch command. The project tells users not to install it from an MCP or plugin marketplace because those commands are outdated. License split: SolidLSP MIT, application GPL-3.0-or-later. The README does not print the string "written in Python"; the uv tool install pinned to CPython 3.13 is the packaging evidence. A coding-agent list gives an alternate one-shot `uvx --from git+https://github.com/oraios/serena serena start-mcp-server`, which the upstream README now warns away from marketplace-style commands. — [Serena README](https://raw.githubusercontent.com/oraios/serena/master/README.md); [awesome-mcp-for-coding-agents](https://github.com/swarmclawai/awesome-mcp-for-coding-agents)
- That same coding-agent list, which claims each entry had a commit within about 90 days of review and ships a stdio one-liner, also lists: `mark3labs/mcp-filesystem-server` installed with `go install` as a single static binary; `isaacphi/mcp-language-server` with `go install`; Desktop Commander with `npx -y @wonderwhy-er/desktop-commander@latest setup`; `tumf/mcp-text-editor` with `uvx mcp-text-editor`; DBHub with `docker run --rm -i bytebase/dbhub --transport stdio`. Treat the list as a secondary install catalog, not as upstream READMEs. — [awesome-mcp-for-coding-agents](https://github.com/swarmclawai/awesome-mcp-for-coding-agents)
- Official reference-server policy: servers in `modelcontextprotocol/servers` are examples. The steering group tells users who want a directory to use the MCP Registry instead. — [modelcontextprotocol/servers](https://github.com/modelcontextprotocol/servers)

### Inferences

- "Popular" in 2025-2026 means "the install line in host docs and curated lists," not marketplace rank. Those lines are `npx`, `docker`, `uvx`/`uv tool install`, or `go install`. Git clone is the marketplace transport for plugins, not the usual way a user starts a server.
- A Python structural tool is in the same install family as Serena and the official Git/Fetch servers, not in the `npx` family of the TypeScript reference servers.
- Context7's 2026 move toward `npx ctx7 setup` plus a remote URL shows a split: documentation servers went remote; code-reading servers stayed local stdio.

### Gaps

- ast-grep's MCP server was not opened. A secondary list mentions `uvx --from git+https://github.com/ast-grep/ast-grep-mcp ast-grep-server`. The language of that wrapper was not verified. The ast-grep CLI's own implementation language was not re-checked here.
- repomix was not found in the sources opened in this pass. No language or install line is recorded.
- Sourcegraph Cody MCP is tagged TypeScript by mcpHQ, and AgentSidekick says Sourcegraph Cody the product had no documented MCP or skills support as of 21 November 2026. Those two claims can both be true (a server exists; the Cody product docs do not advertise the protocol). This pass did not open the Sourcegraph repo.
- No download or star counts were verified except the archived Roo repo page, which is irrelevant to current installs. Serena's GitHub HTML view returned an empty star count in one fetch; that number is discarded.

## Do marketplaces require a language, or only a command?

### Takeaway

They require a manifest and a command, not a language. The portable rule is one executable token. Hosts differ in where the manifest sits and in which extra files they will load. The only language-locked extension type found is the GitHub Copilot CLI extension, which official docs describe as JavaScript.

### Cited Findings

- Agent Plugins stdio `command` must be a single executable token, bare or `./`-relative. No compiler, runtime, or language field exists in the manifest. Unknown top-level manifest fields are ignored. Client-specific data goes under `extensions`. — [Agent Plugins specification](https://agent-plugin.org/en/specification)
- Claude Code marketplaces list plugins and where to fetch them. The plugin's MCP entry is a command string. Examples use `node`, a bundled binary, or `npx`-style launchers. Nothing in the plugin overview requires TypeScript. — [Plugins overview](https://code.claude.com/docs/en/plugins/overview); [MCP in Claude Code](https://code.claude.com/docs/en/mcp)
- Cursor docs: "Write MCP servers in any language that can print to stdout or serve an HTTP endpoint - Python, JavaScript, Go, etc." Marketplace plugins are Git repositories submitted for manual review. — [Cursor MCP](https://cursor.com/docs/mcp); [Cursor plugins](https://cursor.com/docs/plugins)
- Copilot: Agent Plugins 1.0 `mcp.json` is the shared MCP slot. Legacy CLI plugins use `.mcp.json`. JavaScript is specified for Copilot CLI extensions (tools and slash commands with session state), which are a different component from MCP and can be bundled inside a plugin. LSP is yet another command config (`lsp.json` or `com.github.copilot/lsp.json`). — [Copilot plugins](https://docs.github.com/en/copilot/concepts/customizations/plugins); [Copilot extensions](https://docs.github.com/en/copilot/concepts/customizations/extensions)
- Codex/ChatGPT packaging stores skills and `mcp.json` at fixed paths and does not name a language. ChatGPT web's Plugin Creator path hosts the MCP server on Sites, which is a remote deployment, not a local binary. Local Codex clients still accept a stdio command. — [Package your plugin](https://developers.openai.com/plugins/build/plugins); [ChatGPT MCP](https://learn.chatgpt.com/docs/extend/mcp.md)
- OpenCode and Cline have no marketplace language gate in the pages fetched. Both accept a local command array or command-plus-args. — [OpenCode MCP](https://opencode.ai/docs/mcp-servers/); [Cline MCP](https://docs.cline.bot/mcp/mcp-overview)

### Inferences

- A marketplace submission for this tool should ship a small launcher binary or a `uv`-pinned console script, and point `command` at it. The marketplace will not build a Python package for the user.
- Putting `npx` or `uvx` in `command` satisfies hosts that resolve bare names from `PATH`. It fails on machines where that tool is absent, and Agent Plugins forbids depending on a `PATH` the plugin itself configured.
- For a fully offline tool, a plugin-relative `./` executable matches the spec better than a downloader command. `uvx` and `npx` both fetch on first run unless the cache is already warm.

### Gaps

- Review rules for the Claude, Cursor, and Copilot marketplaces (security review, whether they execute the command during review, whether they ban `uvx`) were not opened.
- Whether Copilot CLI's JavaScript extensions are Node, Deno, or an embedded runtime was not opened beyond the word "JavaScript."

## What pain do Python MCP servers hit on end-user machines, and how do successful ones avoid it?

### Takeaway

The official Python SDK v2 requires Python 3.11 or newer, so a `python` or `pip` command on the user's machine is the failure mode. Servers that install cleanly do not use the system interpreter. They tell the user to install uv once, then `uv tool install -p 3.13 <package>` or `uvx <package>`, which builds an isolated environment and can download a Python. `pipx` is the older equivalent. Node servers have the same class of problem: Context7 now requires Node 22.13+, and a secondary 2026 guide says the October 2026 TypeScript reference servers require Node 24.

### Cited Findings

- MCP Python SDK v2: "Python 3.11+." Install documented on a secondary roundup as `pip install "mcp[cli]"`. — [MCP Python SDK](https://py.sdk.modelcontextprotocol.io/); [eSEOspace, checked 28 October 2026](https://eseospace.com/blog/mcp-official-sdks/)
- Serena's quick start says uv is the only prerequisite, then `uv tool install -p 3.13 serena-agent`. The `-p 3.13` flag selects the interpreter, so the project does not accept whatever `python3` is on `PATH`. — [Serena README](https://raw.githubusercontent.com/oraios/serena/master/README.md)
- A guidebook last updated 21 October 2026, tracking spec 2026-07-28, says most "it doesn't work" reports come from unpinned runtimes. It states Node 20 reached end of life in April 2026, Python 3.11 is required by Python SDK v2, and official TypeScript reference servers v2.0.0 (October 2026) require Node 24. It shows `uvx mcp-server-git` and `uvx mcp-server-git==2026.6.4` as the reference-style Python launch, with `pipx run` as the fallback, and gives the uv install line `curl -LsSf https://astral.sh/uv/install.sh | sh`. This is a curriculum site, not an Astral or MCP announcement. The Node 24 claim was not re-checked against the filesystem package's `engines` field in this pass. The filesystem README fetched here says "Node.js server" and does not state a Node major. — [MCP server installation guide](https://github.com/ai-infra-curriculum/ai-agent-guidebook/blob/main/guides/mcp-servers/installation.md); [Filesystem README](https://github.com/modelcontextprotocol/servers/blob/main/src/filesystem/README.md)
- Project READMEs describe the two Python install shapes. `uvx` builds an ephemeral environment and runs a console script (`uvx uiautomator2-mcp-server stdio`, `uvx changex-mcp`, `uvx --from <git-or-path> inkscape-mcp`). `uv tool install` and `pipx install` put a console script on `PATH` in an isolated environment. Those READMEs still say the package itself requires Python 3.11 or 3.12 when the user installs with pip into an existing environment. uv's own installer is a shell script on macOS/Linux and a PowerShell script or `winget install --id=astral-sh.uv` on Windows. — [uiautomator2-mcp-server](https://github.com/tanbro/uiautomator2-mcp-server); [changex INSTALL.md](https://github.com/ArioMoniri/changex/blob/main/docs/INSTALL.md); [inkscape-mcp install](https://github.com/jjjsood/inkscape-mcp-server/blob/main/docs/install/install.md)
- Those same READMEs note a stdio server waits on stdin and looks hung if a person runs it in a terminal. Hosts are expected to spawn it. A pip-only config falls back to `python -m <module>`, which reintroduces the system-interpreter problem. — [changex INSTALL.md](https://github.com/ArioMoniri/changex/blob/main/docs/INSTALL.md)
- Context7's current CLI path requires Node.js 22.13 or newer (`npx ctx7 setup`). That is the JavaScript-side version of the same end-user pin. — [upstash/context7](https://github.com/upstash/context7)
- Claude Code can hide the runtime from the user by shipping an executable in `bin/` and putting that directory on the tool `PATH` while the plugin is enabled. That does not apply to claude.ai or Cowork, which refuse a plugin with top-level `bin/`. Agent Plugins' equivalent is `command: "./bin/server"`. — [Claude Code plugin components](https://code.claude.com/docs/en/plugins/components); [Agent Plugins specification](https://agent-plugin.org/en/specification)

### Inferences

- For a Python CLI that is also a stdio MCP server, the install line that matches 2026 practice is `uv tool install -p 3.13 <name>` (persistent `privrepomap` and `privrepomap-mcp` on `PATH`) or `uvx <name>` inside the host's MCP `command`. Both avoid a user-managed venv.
- `uvx` as the MCP `command` still requires uv on the machine, and the first launch needs a network unless the cache is warm. That conflicts with an offline promise unless the plugin vendors uv's cache or a frozen binary.
- A single binary (PyInstaller, or a Go/Rust rewrite of the server shim) is the pattern GitHub's server and the Go filesystem servers use when they do not want a language runtime. This pass did not find a first-party Python MCP server that documents a PyInstaller build as its primary install.
- Windows is covered by uv's PowerShell installer and by Agent Plugins allowing `.bat`/`.cmd` as the one command token. A `#!/bin/bash` plugin `bin/` script, which is what Claude's own example uses, is not a Windows strategy.

### Gaps

- No source in this pass measured how often Python MCP servers fail on Windows specifically (Store Python aliases, missing `python.exe`, pip needing `--user`). The failure mode is inferred from the SDK's 3.11 floor and from projects refusing to call system `python`.
- uv's behavior when it must download a Python interpreter, and whether that download can be disabled for an offline install, was not opened in Astral's docs in this pass.
- No 2026 source here compared pipx versus uv adoption among MCP servers with numbers.

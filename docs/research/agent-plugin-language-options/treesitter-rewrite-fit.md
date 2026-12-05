> Research input, December 2026. Decision: stay in Python; install via `uv tool install` (see [README](../../README.md)).

# Tree-sitter rewrite fitness for an offline repository mapper

Survey date: 5 December 2026. Scope is fitness and ecosystem support for rewriting privrepomap (tree-sitter tags, PageRank, SQLite symbol index, CLI, stdio MCP, offline after grammars are installed) as a native client on Windows, macOS, and Linux. No port plan.

The current Python package depends on `tree-sitter`, `tree-sitter-language-pack` (>= 1.29), `grep-ast`, `networkx`, `diskcache`, `fastmcp`, `pathspec`, and `pygments`. Map time refuses to download: `get_language_cache_only` loads a grammar already on disk, and `privrepomap-fetch-grammars` is the only networked step (`src/privrepomap/grammars.py`).

## tree-sitter binding maturity and grammar distribution

### Takeaway

Official bindings in 2026 cover Rust, Go, Node, WASM JavaScript, and Python, and they all compile the same `.scm` query source against a `Language`. C++ is third-party only; the C API is the real interface. Python's `tree-sitter-language-pack` is no longer Python-only: the same xberg.io pack publishes Rust, Node, Go, C#, a C FFI, and a WASM build. What Python still does not hand you by default is a native client with the catalog already inside the binary. Default Python, Node, Go, Elixir, and Zig packages download parsers on first use. Static linking of the catalog is a build mode (Rust env vars, the prebuilt `ts-pack` CLI, the C FFI, and C#), not the default library install.

### Cited Findings

- Official Tree-sitter bindings listed on the project docs: C#, Go, Haskell, Java (JDK 22+), JavaScript (Node.js), JavaScript (Wasm), Kotlin, Python, Rust, Swift, Zig. Third-party bindings include C++ and a second Go, with an explicit warning that some bindings may be incomplete or out of date. — [Tree-sitter introduction](https://tree-sitter.github.io/tree-sitter/index.html)
- The C API in `tree_sitter/api.h` is the surface other bindings wrap. `ts_query_new` takes a language plus a source string of S-expression patterns. — [Query API](https://tree-sitter.github.io/tree-sitter/using-parsers/queries/4-api.html), [api.h](https://github.com/tree-sitter/tree-sitter/blob/master/lib/include/tree_sitter/api.h)
- Rust bindings ship in-tree (`tree-sitter` crate). A language is a separate crate (`tree-sitter-rust` and the like) whose `LANGUAGE` symbol is compiled into the binary. The crate can also load a Wasm grammar when the `wasm` feature is on. The README example pins `tree-sitter` 0.24. — [Rust binding README](https://github.com/tree-sitter/tree-sitter/blob/master/lib/binding_rust/README.md)
- Official Go bindings are `github.com/tree-sitter/go-tree-sitter` (repo created 2024-08-13). No grammars are included; each grammar is a separate module such as `tree-sitter-javascript/bindings/go`. Objects that allocate from C (`Parser`, `Tree`, `Query`, `QueryCursor`, and others) must be `Close`d because of cgo finalizer bugs. The same README shows loading a grammar at runtime with `purego` from `libtree-sitter-PARSER_NAME.so` on Linux and macOS. — [go-tree-sitter](https://github.com/tree-sitter/go-tree-sitter/)
- Node bindings are the `tree-sitter` npm package (docs title the API at v0.25.1). Grammars are separate npm packages (`tree-sitter-javascript`). `Query` is constructed from a source string and is tied to one language. — [node-tree-sitter](https://tree-sitter.github.io/node-tree-sitter/), [Query class](https://tree-sitter.github.io/node-tree-sitter/classes/Parser.Query.html)
- Web bindings expose the same model: `Query` is created from an S-expression string and run with `matches(node)`. — [binding_web query.ts](https://github.com/tree-sitter/tree-sitter/blob/1ffd612b/lib/binding_web/src/query.ts)
- Per-language Rust crates also `include_str!` their own `queries/tags.scm` (example: `tree-sitter-cpp`). That is the grammar's tags query, not an application-specific one. — [tree-sitter-cpp Rust binding](https://github.com/tree-sitter/tree-sitter-cpp/blob/e5cea0ec/bindings/rust/lib.rs)
- PyPI `tree-sitter-language-pack` 1.29.0 is the xberg.io project ("Pre-compiled tree-sitter grammars for 371 programming languages"), Python >= 3.11, depending on `tree-sitter` >= 0.23. Authors: Na'aman Hirschfeld and Tobias Perlstein. Grant Jenks' older `py-tree-sitter-languages` is unmaintained and points at a language pack as the replacement; that older project shipped grammars inside the wheel. — [PyPI 1.29.0](https://pypi.org/project/tree-sitter-language-pack/), [grantjenks/py-tree-sitter-languages](https://github.com/grantjenks/py-tree-sitter-languages)
- The live installation guide (fetched this session) says the pack is published for Python, Node.js, Rust, Go, Java, C#, Ruby, Elixir, PHP, Dart, Kotlin Android, Swift, Zig, C FFI, and WebAssembly. Stated floors: Python 3.11+, Node.js 22+, Rust 1.99+, Go 1.27+, JDK 25+, .NET 10. Node prebuilds: Linux x64 and arm64, macOS x64 and arm64, Windows x64. The Go binding "uses cgo and links against the pre-compiled C FFI library." — [Installation](https://docs.tree-sitter-language-pack.xberg.io/getting-started/installation/)
- Same installation page, on who downloads: "Most published packages (Python, Node.js, Go, Elixir, Zig) compile no grammars in and fetch them on demand." "The C FFI and C# packages ship with all 426 linked in; the WebAssembly package ships a fixed 31-grammar subset and cannot download more." — [Installation](https://docs.tree-sitter-language-pack.xberg.io/getting-started/installation/)
- Same page, on the CLI: Homebrew, Scoop, and `cargo binstall ts-pack-cli` install a prebuilt binary "which has all 426 grammars statically linked." `cargo install ts-pack-cli` compiles from source with no grammars linked, so a fresh install reports `0 language(s)` until `ts-pack download --all`. The CLI also has `ts-pack mcp`. — [Installation](https://docs.tree-sitter-language-pack.xberg.io/getting-started/installation/)
- Catalog size is not stable across the project's own pages, checked the same day. The installation page says 426 grammars, then in the same paragraph says `ts-pack list` prints 432 names (426 + 6 aliases) and also that `wc -l` is 379 covering 377 names. The GitHub README snippet, the architecture page, the crates.io 1.28.1 description, and the PyPI 1.29.0 summary still say 371. Java/C#/Swift install snippets on the installation page pin version 1.14.3 while PyPI shows 1.29.0 and crates.io shows 1.28.1. — [Installation](https://docs.tree-sitter-language-pack.xberg.io/getting-started/installation/), [GitHub README search capture](https://github.com/xberg-io/tree-sitter-language-pack/), [Architecture](https://docs.tree-sitter-language-pack.xberg.io/concepts/architecture/), [crates.io 1.28.1](https://crates.io/crates/tree-sitter-language-pack), [PyPI 1.29.0](https://pypi.org/project/tree-sitter-language-pack/)
- Default native runtime: a `parsers.json` manifest on GitHub releases points at one bundle per `{os}-{arch}` (linux/macos/windows, x86_64/aarch64, macOS arm spelled `arm64`). First use downloads and extracts that bundle; the process `dlopen`s / `LoadLibrary`s the grammar and resolves `tree_sitter_<name>`. WASM does not use this cache. — [Architecture](https://docs.tree-sitter-language-pack.xberg.io/concepts/architecture/), [Download model](https://docs.tree-sitter-language-pack.xberg.io/concepts/download-model/)
- Rust static link without a runtime download is a compile-time switch, not the published default. `TSLP_LANGUAGES=python,rust,javascript` selects grammars; `TSLP_LINK_MODE=static` links them into the binary. `default-features = false` drops the `download` feature. `build.rs` compiles each selected `parser.c`. Their CI builds the C FFI that way for a small set (python, rust, javascript, typescript, go, html, css, json, gherkin), not for the whole catalog. — [Building from source](https://docs.tree-sitter-language-pack.xberg.io/guides/building/), [ci-e2e.yaml](https://github.com/xberg-io/tree-sitter-language-pack/blob/main/.github/workflows/ci-e2e.yaml)
- Host passthrough: `get_language()` is documented to return the host `Language` (`tree_sitter.Language` in Python, the npm `Language` in Node, `*tree_sitter.Language` from `go-tree-sitter` v0.24+), so queries run on the official binding rather than a private wrapper. The C FFI returns `const TSLanguage *`. — [Host-native passthrough](https://docs.tree-sitter-language-pack.xberg.io/concepts/language-passthrough/)
- Grammars in the README snippet are ABI 14, described as backwards compatible with tree-sitter 0.21–0.26, with exceptions at ABI 15 whose `parser.c` is too large to regenerate. Named ABI 15 exceptions include `cpp` and `csharp`. The pack also bundles `highlights`, `injections`, `locals`, `tags`, `indents`, and `folds` `.scm` files per grammar, and the tags column is not universally available (some languages are `n/a` or `blocked`). — [GitHub README search capture](https://github.com/xberg-io/tree-sitter-language-pack/), [Architecture](https://docs.tree-sitter-language-pack.xberg.io/concepts/architecture/)
- privrepomap does not call downloading `get_language()` at map time. It calls `get_language_cache_only` when the installed pack provides it, and it refuses a 1.x pack that lacks that function. — `src/privrepomap/grammars.py`

### Inferences

- The same `.scm` text is portable across official bindings because a query is source compiled by the shared C engine against one grammar. It is not portable across grammar versions when node types or fields differ. privrepomap's own tag queries are the asset to keep; the pack's bundled `tags.scm` is a different query set and is missing or blocked for some languages.
- For a native offline client, the useful pack feature is static link (`TSLP_LINK_MODE=static`, the prebuilt `ts-pack` binary, or the C FFI / C# builds), not `pip install` / `npm install` / `go get` of the default packages. Those three still download, which is the behavior privrepomap already has to wall off.
- Linking "all grammars" is demonstrated for the prebuilt CLI and claimed for the C FFI and C# packages. The library build docs and CI only show a selected subset. Binary size and compile time for a full static catalog were not measured here. ast-grep and treetags both refuse to link every grammar for size reasons (see next section).
- Go does not get a cgo-free parser path out of the language pack: that binding links the C FFI. The official Go binding is also cgo, with `purego` `dlopen` as an explicit alternative on Linux and macOS. A pure-Go binary would still have to ship per-platform parser shared libraries.
- Windows arm64 is absent from the Node prebuild matrix on the installation page. A Node or Bun client that depends on `@xberg-io/tree-sitter-language-pack` does not, on that page, have a stated Windows ARM binary.

### Gaps

- `get_language_cache_only`, which privrepomap requires, was not confirmed in the current pack docs. Those docs describe `get_language()` (auto-download when the `download` feature is on) and a `Pack` type. Whether 1.29 still exposes the cache-only function is unverified here.
- Predicate coverage (`#eq?`, `#match?`, `#any-of?`) was not audited per binding. The C engine implements them; a binding can still fail to surface custom predicates.
- The `purego` example is Linux and macOS. Windows `LoadLibrary` via purego was not shown.
- No measurement of static-binary size for 30 vs 300 grammars.
- The 371 vs 426 catalog contradiction was not resolved. Do not quote a single language count as fact.

## How comparable tools ship

### Takeaway

Nothing in this set is a polyglot tree-sitter PageRank index with a SQLite store and an MCP server. ast-grep is the closest shipping model (Rust, grammars compiled in, one binary also wrapped for npm, pip, Homebrew, Scoop). aider's repo map is the closest algorithm (Python, tags plus PageRank, not persisted, not MCP). Serena is the closest MCP product (a Python 3.13 tool over language servers, not tree-sitter, and not offline until language servers are prefetched). Universal Ctags is the closest plain symbol index. rust-analyzer, gopls, and SCIP are semantic and per language.

### Cited Findings

- ast-grep is a Rust CLI for structural search, lint, and rewrite on tree-sitter ASTs. Install paths named in the README: npm (`@ast-grep/cli`, Node.js 20+), pip (`ast-grep-cli`), Homebrew, `cargo install ast-grep --locked`, cargo-binstall, Scoop, MacPorts, nix, mise. — [ast-grep README](https://github.com/ast-grep/ast-grep/)
- Built-in languages are a fixed list of about thirty, not a downloadable catalog: Bash, C, C++, C#, CSS, Elixir, Go, Haskell, HCL, HTML, Java, JavaScript, JSON, Kotlin, Lua, Markdown, Nix, PHP, Python, Ruby, Rust, Scala, Solidity, Swift, TypeScript, TSX, YAML, Zig. They are optional crate dependencies (`tree-sitter-python` 0.25.0, `tree-sitter-cpp` 0.23.0, `tree-sitter-typescript` 0.23.2, and so on) under the default `builtin-parser` feature. — [Language list](https://ast-grep.github.io/reference/languages), [crates/language/Cargo.toml](https://github.com/ast-grep/ast-grep/blob/main/crates/language/Cargo.toml)
- aider's `repomap.py` parses with tree-sitter, reads a `.scm` tags query, yields `def`/`ref` tags from captures named `name.definition.*` and `name.reference.*`, and if a file produced defs and no refs it backfills reference names with Pygments. A flag `USING_TSL_PACK` changes how captures are walked. Ranking in the surrounding file is the conversation-biased name-match graph described by secondary writeups of this same source. — [aider/repomap.py](https://github.com/Aider-AI/aider/blob/main/aider/repomap.py)
- A secondary comparison of that file: edges are name-match file-to-file (every file that defines the name), PageRank is personalized to the chat, output is trimmed to a token budget, and the graph is discarded. It is not a persisted caller index. — [CodeGraph BENCHMARK.md](https://github.com/sina-parsania/CodeGraph/blob/main/docs/BENCHMARK.md)
- Serena installs as a Python tool: `uv tool install -p 3.13 serena-agent`. It exposes symbol search, outlines, references, and edits over MCP. The default backend is language servers (LSP), with a paid JetBrains plugin as the alternative. The README lists 40+ languages, including GDScript, C/C++, Go, Rust, Python, TypeScript, and Swift. Language-server dependencies "are normally downloaded when a project using the respective language is first activated." Offline prep is an explicit command: `serena download-ls-dependencies python typescript`. — [Installation](https://oraios.github.io/serena/02-usage/010_installation.html), [Language support](https://oraios.github.io/serena/01-about/020_programming-languages.html), [README](https://github.com/oraios/serena/)
- Universal Ctags generates an index (tag) file of language objects for editors. The project describes itself as the maintained continuation of Exuberant Ctags, with an extended C/C++ parser and optlib regex languages. The fetched README does not give a language-percentage breakdown or a package-manager matrix. — [universal-ctags](https://github.com/universal-ctags/ctags/)
- treetags is a Rust (`cargo build --release`) tree-sitter tags generator aimed at Vim. It does not link every grammar: Dart, Zig, Swift, Kotlin, Terraform, Objective-C, and OCaml use downloaded grammars "due to binary size constraints." Users can add a language with a precompiled grammar plus a tags query. The README calls Universal Ctags more mature and broader. — [treetags](https://github.com/jha-naman/treetags)
- Semgrep's own contributing docs add languages by pinning an upstream tree-sitter grammar and generating an OCaml parser (`libs/ocaml-tree-sitter-semgrep`, `upstream-grammars.json`, tree-sitter CLI version per grammar, example pin `0.26.3`). A secondary audit calls the Semgrep CLI "Python" and slow relative to ast-grep. Both can be true (Python front door, OCaml core); this survey did not open Semgrep's release packaging. — [Adding a language](https://docs.semgrep.dev/contributing/adding-a-language), [grammar doc](https://github.com/semgrep/semgrep/blob/develop/libs/ocaml-tree-sitter-semgrep/doc/add-or-update-grammar.md), [js-tooling audit](https://tangled.org/aesthetic.computer/core/blob/main/reports/js-tooling-audit.md)
- A secondary overview of index formats: tree-sitter tags (the aider method) do not resolve which `connect` a call refers to. SCIP is Sourcegraph's protobuf index with per-language indexers for TypeScript, Java and other JVM languages, Python via Pyright, Go, C and C++, and rust-analyzer can emit SCIP. LSIF is the older JSON-lines dump. — [Language servers and code indexes](https://valery.tech/projects/code-intelligence/language-servers-and-code-indexes/)
- The same secondary audit treats `scip-typescript` as a Node compiler indexer with upstream guidance of `--max-old-space-size=16000`, and treats Universal Ctags as the cheap index (one measured repo: 16.7 s, 36 MB RSS). That measurement is one person's machine, not a benchmark to generalize. — [js-tooling audit](https://tangled.org/aesthetic.computer/core/blob/main/reports/js-tooling-audit.md)
- `ts-pack`, the language-pack CLI, is itself a distributed native binary (Homebrew, Scoop, cargo-binstall) and starts an MCP server with `ts-pack mcp`. That is a parser/catalog MCP, not a PageRank repository map. — [Installation](https://docs.tree-sitter-language-pack.xberg.io/getting-started/installation/)

### Inferences

- Closest analogue by product surface (local symbols over MCP): Serena. It fails the offline-after-install rule unless `download-ls-dependencies` is part of install, and its answers are only as good as each language server. It does not store a tree-sitter symbol graph in SQLite.
- Closest analogue by distribution (one native binary, grammars inside, installable on macOS, Windows, and Linux without a Python runtime): ast-grep. Its catalog is the set of grammars you are willing to compile in. That is the practical ceiling privrepomap would hit in Rust too, unless it accepts the language pack's static-link build and the resulting binary size.
- Closest analogue by algorithm: aider repo map. A rewrite can keep the `.scm` files and the ranking idea. aider does not show how to ship a persistent index or an MCP server.
- Closest analogue by persistent symbol file: Universal Ctags. No PageRank, no reference graph, no MCP.
- rust-analyzer and gopls were not re-fetched. Serena documents Rust and Go as LSP backends, and the secondary SCIP overview says rust-analyzer can emit SCIP. They are single-language semantic servers. They are a poor template for a polyglot offline mapper and a good template only if the product goal changes from "structural map" to "compiler-accurate navigation for one language."
- grep-ast was not fetched. It is a current Python dependency of privrepomap. aider's map code shows the behavior that has to be reimplemented (capture walking, Pygments backfill, token-budgeted rendering), whether or not that code still lives in grep-ast.

### Gaps

- tree-sitter CLI install channels (cargo vs npm `tree-sitter-cli`) were not fetched this session.
- rust-analyzer and gopls READMEs were not fetched. Implementation language and current release vehicle are not cited from primary pages here.
- Sourcegraph's own SCIP indexer list was not fetched. The indexer inventory above is one secondary article.
- Semgrep's 2026 binary vs pip distribution was not fetched from Semgrep's install page.
- grep-ast's README and whether it still owns `TreeContext` were not fetched.
- No primary page was found that already combines a local SQLite symbol index with stdio MCP and tree-sitter PageRank. Absence is this search, not a proof none exists.

## MCP SDK maturity

### Takeaway

stdio MCP is newline-delimited JSON-RPC over a client-launched subprocess. Any language can implement a server without an SDK. Official SDKs as of the 2026-07-28 docs put TypeScript, Python, C#, Go, Rust, and Ruby at Tier 1. There is no C or C++ SDK on that list. For this tool the SDK is a convenience around `initialize` / `tools/list` / `tools/call`; it is not a reason to pick or reject a language, except that C++ would hand-roll the protocol.

### Cited Findings

- The 2026-07-28 transports overview: MCP messages are UTF-8 JSON-RPC. A transport only frames them. stdio is newline-delimited messages on the standard streams of a subprocess. Streamable HTTP is the other standard binding. Custom transports are allowed if they keep the JSON-RPC message format. — [Transports overview](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports)
- stdio rules: the server reads JSON-RPC from stdin and writes JSON-RPC to stdout, one message per line, no embedded newlines. The server must not write anything else to stdout. stderr is for logging. The client launches the process and shuts it down by closing stdin. The page also says the wire format itself is not special to standard streams and can be reused on a socket. — [stdio](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/stdio)
- Official SDK table on the 2026-07-28 docs page: TypeScript, Python, C#, Go, Rust, Ruby are Tier 1. Java is Tier 2. Swift, PHP, and Kotlin are Tier 3. Repositories are under `modelcontextprotocol/`. The page says every listed SDK can build servers and clients and supports local and remote transports. It does not list C or C++. — [SDKs](https://modelcontextprotocol.io/docs/2026-07-28/sdk)
- A secondary writeup dated 28 October 2026 (reviewed 16 November 2026) restates those tiers and adds release numbers it says were read from GitHub that day: TypeScript v2.4.0 (23 Oct 2026), Python v2.3.0 (2 Oct 2026), C# v2.3.0 (20 Oct 2026), Go v1.8.0 (14 Sep 2026), Rust `rmcp` v3.8.0 (26 Oct 2026), Ruby v1.8.2 (27 Oct 2026), Java v2.1.0 (16 Oct 2026). It says Tier 1 requires a 100% conformance pass and "all non-experimental features," and that protocol extensions such as Tasks and MCP Apps are not required at any tier. It says the TypeScript v2 line implements the 2026-07-28 spec and that v1 receives fixes for at least six months after 2026-07-27. Treat the version numbers as secondary. — [eSEOspace SDK roundup](https://eseospace.com/blog/mcp-official-sdks/)
- privrepomap's current server is Python `fastmcp`, with telemetry env vars set before that import. That is a third-party wrapper, not the official `modelcontextprotocol/python-sdk` package name. The official Python SDK is still the Tier 1 entry above.

### Inferences

- A stdio server for two tools (`repo_map`, `search_identifiers`) plus the v0.2 navigation tools is small enough to hand-roll from the spec. The SDK pays off for protocol revisions, cancellation, and conformance, not for the tool bodies.
- Rust, Go, TypeScript, and Python all have Tier 1 SDKs, so MCP does not separate them. C++ is the language that would own the JSON-RPC loop itself.
- The 2026-07-28 stdio page says servers do not write JSON-RPC requests to stdout. Someone implementing from the 2025-11-25 memory of the spec (where the server could request sampling from the client) would get the direction rules wrong. A hand-rolled C++ server has to track the revision it claims.

### Gaps

- Tier definitions were not fetched from the official "SDK Tiering System" page. The conformance percentages come from the secondary article.
- SDK release versions were not confirmed on each GitHub releases page.
- Whether `fastmcp` 2.x tracks the official Python SDK 2.3 / the 2026-07-28 spec was not checked.
- No C++ MCP library, official or otherwise, was searched for beyond the official SDK list.

## SQLite

### Takeaway

Every candidate can embed SQLite. Rust (`rusqlite` with `bundled`) and C/C++ (the amalgamation) put SQLite inside the binary with no system library. Go can do that without cgo via `modernc.org/sqlite`, or with cgo via `mattn/go-sqlite3`. Node's `node:sqlite` is in the Node binary and still marked release candidate. Bun has `bun:sqlite` and `node:sqlite` on an in-tree amalgamation, but the Bun build script says macOS `dlopen`s the system `libsqlite3.dylib`. Python's `sqlite3` is already in the standard library. The database is not the hard part of this rewrite.

### Cited Findings

- `rusqlite` 0.43.0 with feature `bundled` compiles SQLite from source through `libsqlite3-sys` and links it. The README says that bundled source is SQLite 3.54.1 as of `rusqlite` 0.43.0 / `libsqlite3-sys` 0.40.0. Without `bundled`, the crate looks for a system SQLite via pkg-config or vcpkg. Base support is SQLite >= 3.45.3. The README advises applications that own their database file to enable `bundled`, and libraries not to. — [rusqlite](https://github.com/rusqlite/rusqlite/)
- `modernc.org/sqlite` is a `database/sql` driver described as a cgo-free port of the SQLite amalgamation, transpiled to Go, with generated files per `GOOS`/`GOARCH`. Canonical repo is `gitlab.com/cznic/sqlite`; GitHub `modernc-org/sqlite` is a mirror. — [pkg.go.dev modernc.org/sqlite](https://pkg.go.dev/modernc.org/sqlite)
- `mattn/go-sqlite3` is cgo. The README: set `CGO_ENABLED=1` and have `gcc` on `PATH`. Cross-compiles need a target `CC`. The README's "build once, then compile the app without gcc" claim is disputed by maintainers on issue #855: a later `CGO_ENABLED=0` build recompiles the package into a stub that panics ("Binary was compiled with 'CGO_ENABLED=0', go-sqlite3 requires cgo to work"). — [README](https://github.com/mattn/go-sqlite3/blob/master/README.md), [issue #855](https://github.com/mattn/go-sqlite3/issues/855)
- Node `node:sqlite` in the v26.14.0 docs is Stability 1.2, "Release candidate." It left the `--experimental-sqlite` flag in v23.4.0 / v22.13.0 and was marked a release candidate in v25.7.0. It is only available as `node:sqlite`. The API includes `Database`, prepared statements, and `loadExtension`. — [Node SQLite docs](https://nodejs.org/api/sqlite.html)
- Bun's in-repo build script says `bun:sqlite` and `node:sqlite` use the SQLite amalgamation tracked in the Bun repo (`src/jsc/bindings/sqlite/sqlite3.c`). `staticSqlite` is the Linux/Windows default. On macOS both modules `dlopen` system `libsqlite3.dylib` (`LAZY_LOAD_SQLITE=1`). The comment says Apple's build omits `load_extension`, `percentile()`, geopoly, and rbu. A June 2026 pull request says Bun's `node:sqlite` was implemented against that amalgamation and the Node v26.3.0 `test-sqlite-*` suite was brought in passing; that PR text also records an amalgamation bump to 3.53.2. The build script on `main` is the later source for the macOS `dlopen` behavior. — [scripts/build/deps/sqlite.ts](https://github.com/oven-sh/bun/blob/main/scripts/build/deps/sqlite.ts), [PR #32498](https://github.com/oven-sh/bun/pull/32498)
- Python's current map uses the standard-library `sqlite3` module for `.privrepomap/index.db` (project architecture). The stdlib page was not re-fetched this session.

### Inferences

- Shipping one file that opens a SQLite index offline is a solved problem in Rust (bundle), Go (modernc, no cgo), C++ (compile `sqlite3.c`), and Python (stdlib). It is solved in Node only because `node:sqlite` is inside the `node` binary you would be packaging, and that module is still a release candidate as of the v26.14.0 docs.
- A Bun-compiled client on macOS is not, according to Bun's own build script, carrying its own SQLite. It depends on the OS library. That is a distribution bug relative to "installs as a native client," even though Apple ships SQLite.
- Using `modernc.org/sqlite` does not make a Go port cgo-free if tree-sitter is linked with cgo. The database choice cannot cancel the parser choice.

### Gaps

- The Python `sqlite3` docs page and the SQLite amalgamation instructions at sqlite.org were not re-fetched. C++ "compile sqlite3.c into the binary" is inferred from Bun vendoring that amalgamation and from rusqlite's description of compiling the same source, not from a sqlite.org quote in this session.
- `better-sqlite3` as a library (sync API, prebuilds, Node-API version) was not fetched except for its SEA behavior, covered below.
- No comparison of modernc's SQL compatibility or speed against mattn or rusqlite was fetched. modernc is a transpilation; behavioral drift from upstream SQLite is a known class of risk and was not verified here.

## Native-addon tax for Bun and Node

### Takeaway

Yes. Tree-sitter native grammars erase a single JavaScript file. `bun build --compile` can embed a `.node` addon when the bundle contains a static `require` of that file. It does not see parser `.so` / `.dylib` / `.dll` files opened later from a download cache. Node SEA cannot `dlopen` an addon out of its virtual filesystem; the documented path is to write the addon to a real temporary file. `node:sqlite` avoids that for the database only. The WASM language pack is the path that stays free of native addons, and it is a fixed 31-grammar subset with no way to download the rest.

### Cited Findings

- Bun's executable docs: `.node` files can be embedded. The example is `require("./addon.node")`. If a package uses `@mapbox/node-pre-gyp` or a similar runtime lookup, "require the `.node` file directly, or it won't bundle correctly." Sibling shared libraries (the `sharp` / `libvips` case) need `bun build --compile --aot` plus `--asset` of the directory that holds them. — [Bun single-file executables](https://bun.com/docs/compiler/executables)
- Bun pull requests describe the failure mode this project would hit. `require("bindings")("name")` walks from the caller's filename to `build/Release/name.node`. Inside a compiled executable that walk starts at `/$bunfs/root/...` and throws `Could not find module root`. A 2026 change rewrites a static `require("bindings")("name")` so the `.node` is embedded. A later change warns, when compiling, if a package has `prebuilds/`, `binding.gyp`, or `CMakeLists.txt` and no string-literal `require` of its `.node` was embedded. The warning's remedies are `--asset` (needs `--aot`) or a string-literal load. `--aot` refuses `--target`, so the asset remedy is not a cross-compile. — [PR #36713](https://github.com/oven-sh/bun/pull/36713), [PR #35647](https://github.com/oven-sh/bun/pull/35647), [PR #48146](https://github.com/oven-sh/bun/pull/48146)
- The language pack does not load grammars as one statically required `.node`. Native packages download a platform bundle and open each grammar with `dlopen` / `LoadLibrary`. — [Architecture](https://docs.tree-sitter-language-pack.xberg.io/concepts/architecture/)
- Node SEA in the v26.14.0 docs is Stability 1.1, "Active development." It injects a script blob into a `node` binary. With the virtual filesystem, `require` can load bundled JS. "Native addons (`.node` files) cannot be loaded directly from the VFS because `process.dlopen()` requires files on the real file system." The documented workaround is to ship the addon as an SEA asset, write it to a temporary file, and `dlopen` that path. — [Single executable applications](https://nodejs.org/api/single-executable-applications.html)
- `better-sqlite3`'s maintainer, on embedding in SEA: store `better_sqlite3.node` as an asset, write it to disk at runtime, load it with a file-based `require` from `createRequire`, and optionally delete it. "there's currently no way to load native Node addons from memory." A follow-up reported that listing the asset was not enough on its own. — [better-sqlite3 issue #1328](https://github.com/WiseLibs/better-sqlite3/issues/1328)
- Node's own docs for `node:sqlite` make that module a builtin, so a SEA does not need a `better-sqlite3` addon for the database. — [Node SQLite](https://nodejs.org/api/sqlite.html), [SEA](https://nodejs.org/api/single-executable-applications.html)
- `@xberg-io/tree-sitter-language-pack-wasm` is the exception that is actually a JavaScript asset: 31 grammars compiled in, no `Pack` handle, no download API. The native Node package is the one with prebuilds and on-demand parsers. — [Installation](https://docs.tree-sitter-language-pack.xberg.io/getting-started/installation/)
- Official `tree-sitter` on npm is a native binding; grammars are additional native packages. — [node-tree-sitter](https://tree-sitter.github.io/node-tree-sitter/)

### Inferences

- `bun build --compile` of a program that imports `@xberg-io/tree-sitter-language-pack` can at best embed the N-API entry point. The parsers it `dlopen`s from a cache directory are the `sharp`/`libvips` case: extra native files that have to be assets, or a cache that must already exist on the machine. That reintroduces the install-time download privrepomap is trying to leave behind, unless the asset step vendors the bundle.
- A Bun or Node "single file" that is honest about tree-sitter is a self-extracting native binary (SEA temp files, or Bun `--asset` extraction), not a JS script. At that point Rust or Go is the more direct way to produce the same artifact.
- WASM avoids the addon tax and keeps `bun build --compile` in JS-plus-wasm territory. The price is the 31-language cap and no supported way, in that package, to add a grammar without a new build of the wasm module.
- `node:sqlite` removes SQLite from the addon problem. It does not remove tree-sitter from it.

### Gaps

- No experiment was run with `bun build --compile` or Node SEA against `@xberg-io/tree-sitter-language-pack` or `tree-sitter`. The conclusion is from the docs' loading models, not from a failed build log.
- Bun's `--asset` behavior with a directory of `dlopen`'d grammar libraries (as opposed to a `.node` plus a known sibling dylib) was not tested. The docs cover sibling libraries of an addon, which is close but not the same call sequence.
- Whether Bun on macOS still `dlopen`s system SQLite inside `bun build --compile` output was not tested. The build script describes the Bun runtime, which is what `--compile` embeds.

## What a port would have to reimplement

### Takeaway

The expensive part is grammar distribution plus the application policy around it, not PageRank and not SQLite. Query execution, SQLite, stdio MCP, and a gitignore walk have libraries in Rust, Go, and Node. The tag schema, the offline "missing grammar" rule, personalized PageRank, redaction, Godot `res://` tags, C/C++ include linking, and the elided signature rendering do not. Python remains the smallest change if the requirement is "works offline after a fetch." Rust is the smallest change if the requirement is "one native binary per OS, grammars inside, no runtime download."

### Cited Findings

- Parsing and running a query string is the binding's job in C, Rust, Go, Node, and WASM, as cited in the first section. The capture names privrepomap and aider share (`name.definition.*`, `name.reference.*`) are application convention in the `.scm` files. aider walks those names itself. — [aider/repomap.py](https://github.com/Aider-AI/aider/blob/main/aider/repomap.py), [Query API](https://tree-sitter.github.io/tree-sitter/using-parsers/queries/4-api.html)
- PageRank in this repository is already a short pure-Python power iteration. The project guide says `networkx.pagerank` is not used, because it pulled a SciPy/NumPy backend that is not a dependency. `networkx` is still listed in `pyproject.toml` for the graph type. A port reimplements a few dozen lines of arithmetic or calls a graph library; it does not port SciPy. — `pyproject.toml`, repository `CLAUDE.md`
- The offline grammar gate is application policy on top of a library whose default is the opposite. `get_language` in the pack downloads on a cache miss when `download` is enabled. privrepomap calls `get_language_cache_only` and otherwise skips the file. — `src/privrepomap/grammars.py`, [Python API](https://docs.tree-sitter-language-pack.xberg.io/reference/api-python/), [Building from source](https://docs.tree-sitter-language-pack.xberg.io/guides/building/)
- Godot `res://` definitions, autoload names, scene `ext_resource` references, and `[connection]` signal/method references are a separate pass in `godot.py` because tree-sitter does not see them. C/C++ `#include` link tags are a separate pass in `langs.py`. Both are graph-only names filtered out of the rendered map. No surveyed library implements either pass. — repository `CLAUDE.md` (these modules were not re-read line by line for this note)
- aider backfills refs with Pygments when a tags query produced defs and no refs. That fallback is policy, not tree-sitter. — [aider/repomap.py](https://github.com/Aider-AI/aider/blob/main/aider/repomap.py)
- File ranking output is a token-budgeted render of selected tags, not the raw capture list. This survey found no library outside the Python aider/grep-ast line that does that elision. ast-grep's product is pattern search and rewrite, not a budgeted map. — [ast-grep](https://github.com/ast-grep/ast-grep/), [aider/repomap.py](https://github.com/Aider-AI/aider/blob/main/aider/repomap.py)
- MCP tool bodies are application code. The SDKs cover the framing, as cited above. Serena shows that "symbols over MCP" is a product shape people already ship in Python by calling language servers instead of embedding parsers. — [Serena](https://github.com/oraios/serena/), [SDKs](https://modelcontextprotocol.io/docs/2026-07-28/sdk)

### Inferences

- Libraries already cover, well enough that they are not the port's risk: tree-sitter parse and query (all five targets, with C++ on the C API); a large grammar catalog (the xberg pack, every target except a first-party C++ package); SQLite (all five, with the caveats in the SQLite section); stdio MCP SDKs (Rust, Go, TypeScript, Python; not C++); gitignore-aware walks exist in each ecosystem but were not version-pinned in this survey (gap).
- Must be reimplemented regardless of language: the `.scm` capture interpretation and symbol/ref kinds; the cache-only miss behavior; personalized PageRank over the def/ref graph; secret-file refusal, size cap, and binary sniff (the policy, not the walk); redaction; Godot tags; C/C++ include link tags; signature rendering and the token-budget search; the CLI flag surface. Those are the actual port, and they are modest next to proving a static multi-OS grammar build.
- Rough fitness, as a judgment from the findings above, for "native client, Windows/macOS/Linux, offline after grammars are installed":
  1. Rust. Official in-tree binding, per-language crates that link into the binary (the ast-grep model), plus an optional pack crate that can static-link a chosen set. `rusqlite` `bundled`. Tier 1 MCP SDK. The cost is the port of the Python policy code and a decision about how many grammars are worth the binary size.
  2. Go. Official binding since 2024 and a Tier 1 MCP SDK. `modernc.org/sqlite` is cgo-free, but the parser binding is not. Cross-compiling three operating systems means a C toolchain per target, or shipping `dlopen`'d parser libraries next to a pure-Go binary. That is a native client, with a harder release matrix than Rust.
  3. C++. tree-sitter and SQLite are native C already, and the pack's C FFI is the build that claims the full catalog is linked in. There is no official C++ binding and no official MCP SDK. The product surface (CLI, index, MCP, rendering) would be written against C libraries with less help than Rust or Go.
  4. TypeScript on Bun or Node. Best MCP SDK, and SQLite is builtin. Tree-sitter puts native code back in the binary and, for the full catalog, a download or an asset bundle of shared libraries. WASM is the clean JS path and drops the catalog to 31. Reasonable if the team wants TypeScript and will vendor a parser bundle; a poor fit for "one JS file."
  5. Python, if the goal is a native image. It is the best fit to keep. PyInstaller-style freezing was not researched; the pack's default is still a native module plus a downloaded parser cache, which is the same shape as today's install. Choosing Python does not remove the grammar-distribution problem, and it does not produce the kind of binary ast-grep ships.
- Staying on Python and vendoring a prefetched grammar cache next to a documented fetch command meets "offline after grammars are installed" with no rewrite. It does not meet "installs as a native client" in the ast-grep sense. Those are different requirements, and the language choice follows which one matters.

### Gaps

- gitignore library names and versions (Rust `ignore`, Go ignore parsers, Node `ignore`) were not fetched.
- No line counts or time estimates. "Modest" for PageRank and "the hard part is grammars" is a judgment from the library boundaries above, not a measured port.
- PyInstaller, Nuitka, and `cargo-dist` / goreleaser release recipes were not surveyed.
- Windows code signing, macOS notarization, and libc baseline (glibc vs musl) were not surveyed. They matter for a native client and are independent of tree-sitter once the binary links C code.

> Research input, December 2026. Decision: stay in Python; install via `uv tool install` (see [README](../../README.md)).

# Runtime comparison for a single installable CLI and stdio MCP server

Scope: one command-line program that is also a local stdio MCP server, launched often by a coding agent, as of 5 December 2026. Constraints used while reading sources: start quickly, stay offline after the plugin is installed, and do not make the end user create a virtual environment or install a language runtime. These notes record tradeoffs. They do not pick a language.

Primary docs were fetched in this session (Node.js v26.14.0 SEA, current Bun docs on bun.com, Bun 1.4 blog, Deno `deno compile` docs, uv / python-build-standalone / pipx / PyInstaller / PEX / shiv docs, Go `cmd/cgo`, Zig 0.15.1 release notes). Sizes and timings below are tied to the page that measured them. Hello-world figures are not the size or startup of an MCP server that links SQLite.

People shipping MCP servers in the sources below mostly do **not** compile a native binary. The guides that turned up tell clients to run `npx` or `uvx`. A Microsoft packaging design ships per-platform binaries, but still behind an npm wrapper. That is the distribution pattern to compare the compilers against, not a general “best language” ranking.

## One artifact per OS, with no runtime already installed

### Takeaway

Go (cgo off), Rust (musl on Linux), Zig, C, and C++ can each produce one native executable that does not need their toolchain on the user’s machine. Bun `--compile`, Deno `deno compile`, and Node SEA also produce one executable and do not need Bun, Deno, or Node installed **to run**, because they embed a JavaScript runtime. uv, pipx, shiv, and a normal PEX do not meet that bar on a clean machine. PyInstaller, Nuitka, and `pex --scie eager` do, as a file or a small directory. macOS Gatekeeper and Windows SmartScreen are a signing problem for every option; only the JavaScript compilers document the extra step in their own pages.

### Cited Findings

- Node SEA “allows the distribution of a Node.js application conveniently to a system that does not have Node.js installed” by injecting a script blob into a copy of the `node` binary. Stability on the v26.14.0 docs is **1.1 — Active development**. `--build-sea` was added in v25.5.0. — [Single executable applications, Node.js v26.14.0](https://nodejs.org/api/single-executable-applications.html)
- The same page’s platform-support note says single-executable support “is tested regularly on CI only” on Windows, **macOS arm64** (“x64 is not currently supported and is skipped in the tests”), and Linux distributions Node itself supports **except Alpine**, and architectures except s390x. The stated reason is a lack of tools to generate single-executables for the other platforms, not a separate compatibility proof. — [Single executable applications, Node.js v26.14.0](https://nodejs.org/api/single-executable-applications.html)
- `bun build --compile` “bundles all imported files and packages into the executable, along with a copy of the Bun runtime.” Documented targets include Linux x64/arm64 glibc, Linux x64/arm64 musl, Windows x64, Windows arm64, macOS x64, and macOS arm64. — [Single-file executable, Bun docs](https://bun.com/docs/compiler/executables)
- A November 2026 measurement (Bun 1.4.4, built on Ubuntu 24.04 x86_64, hello-world, **only the Linux x64 glibc binary was executed**) reports: Linux x64 104.07 MB, Linux arm64 104.17 MB, Linux x64 musl 97.95 MB, Windows x64 109.93 MB, macOS arm64 85.03 MB, macOS x64 93.62 MB. `file` on the musl build showed dynamic linker `/lib/ld-musl-x86_64.so.1`. The Bun CLI itself on that machine was about 102 MB, so almost all of the file is the runtime. — [Bunの–compileで実行ファイルを作る方法と大きさ](https://neko-note.org/bun-build-compile/) (one blog, 18 Nov 2026)
- Bun’s own 1.4 binary-size table (the `bun` executable, not an app) is smaller than that blog’s compiled hello world: Linux x64 77.0 MB, Linux arm64 76.8 MB, Windows x64 84.8 MB, Windows arm64 75.1 MB, macOS arm64 61.2 MB, macOS x64 66.6 MB, versus Bun 1.3.14. Treat the two tables as different artifacts. — [Bun 1.4](https://bun.com/blog/bun-v1.4)
- `deno compile` embeds the program in `denort`, a stripped runtime “with none of the tooling subcommands.” Cross-compile targets in the current docs: Windows x64 and arm64 (arm64 “supported starting in Deno 2.9.3”), macOS x64 and arm64, Linux x64 and arm64 as `*-unknown-linux-gnu`. The fetched page does not list a musl target. The first compile for a version and target downloads `denort-*.zip` from `dl.deno.land`; later compiles reuse the cache and work offline. — [deno compile](https://docs.deno.com/runtime/reference/cli/compile/)
- Go’s cgo is “disabled by default when cross-compiling.” `CGO_ENABLED=0` disables it; `CGO_ENABLED=1` enables it and, for a cross build, requires a C cross-compiler in `CC`. Files that `import "C"` are not built when cgo is off. — [cmd/cgo](https://pkg.go.dev/cmd/cgo)
- One measured ten-line program (rustc 1.99.0, go 1.27.3, Apple M2 Max; one blog) : Rust release macOS arm64 436,912 bytes, stripped 343,424; Rust `x86_64-unknown-linux-musl` 435,984 and `file` reported `static-pie`; Go default macOS arm64 2,430,274, stripped 1,587,810; Go `CGO_ENABLED=0` Linux amd64 1,527,968 and `file` reported `statically linked`; Go Windows amd64 1,668,608. The same post says the Rust musl target with `rust-lld` needs no C toolchain, while the Rust `gnu` targets need a cross C compiler and linker. — [Deployment and binary size](https://hackingwithrust.com/projects/rust-vs-go/deployment-and-binary-size/) (one blog)
- Zig 0.15.1 release notes describe Zig as a general-purpose language and toolchain, with a support table for many OS/arch targets, cross-compilation to specific glibc versions (glibc 2.42 “is now available when cross-compiling”), and this limit: static linking against **native** glibc is allowed but “not generally a good idea”; Zig’s **bundled** glibc “only provides dynamic glibc,” so that static option does not apply to cross-compiles that use the bundled glibc. The notes still describe breaking standard-library and language changes and call the release “the last bastion defending language stabilization.” — [Zig 0.15.1 release notes](https://ziglang.org/download/0.15.1/release-notes.html)
- A tiny static hello-world bench (hyperfine, AMD Ryzen 7 8845HS, Linux; one repo) lists `zig-raw` at mean 115 µs and 1,312 bytes, and `c-musl` at mean 118 µs and 7,112 bytes. The result snippet was truncated before any Go or Rust row, so those rows are not cited here. — [aca/helloworld-benchmark](https://github.com/aca/helloworld-benchmark)
- PyInstaller “collects copies of all those files — including the active Python interpreter” into one folder or, with `--onefile`, one executable. “They do not need to have Python installed at all.” The output “is specific to the active operating system and the active version of Python”; a build for another OS is produced by running PyInstaller on that OS. — [What PyInstaller Does and How It Does It](https://www.pyinstaller.org/en/stable/operating-mode.html)
- `pex --scie eager` produces “a native executable that contains both a Python interpreter and your PEX’d code,” using Python Standalone Builds, so it runs where a traditional PEX fails with `env: 'python3.11': No such file or directory`. The scie file is larger than the plain PEX. — [PEX with included Python interpreter](https://docs.pex-tool.org/scie.html)
- Shiv’s default shebang is `/usr/bin/env python3`. The zipapp still needs a compatible interpreter on the target. — [shiv CLI reference](https://shiv.readthedocs.io/en/latest/cli-reference.html)
- Traditional PEX has “a major caveat”: the machine must already have a compatible Python on `PATH`, and the shebang must match the interpreter’s filename. — [PEX with included Python interpreter](https://docs.pex-tool.org/scie.html)
- uv’s standalone installer is a downloaded binary (`uv` and `uvx`); installing uv from that installer does not go through pip. Managed CPython builds are downloaded when needed. `UV_OFFLINE` disables network access. A local mirror can be a `file://` URL via `UV_PYTHON_INSTALL_MIRROR`. — [uv installation](https://docs.astral.sh/uv/getting-started/installation/), [uv environment variables](https://docs.astral.sh/uv/reference/environment/), [python-build-standalone running](https://docs.astral.sh/python-build-standalone/running/)
- pipx “prefers a real system Python and only downloads a standalone build as a fallback.” Default `--fetch-python=never` “keeps pipx offline and errors out” if no local interpreter matches. `missing` and `always` download python-build-standalone. — [How pipx works](https://pipx.pypa.io/latest/explanation/how-pipx-works.html), [Standalone Python](https://pipx.pypa.io/stable/how-to/standalone-python.html)
- macOS, Node SEA: the docs tell you to `codesign --sign -` the binary (ad-hoc). An October 2026 walkthrough says a broken signature on Apple Silicon exits 137 until that ad-hoc sign, and that Deno and Bun do this themselves. Windows signing with `signtool` is “optional” and “the unsigned binary would still be runnable.” — [Node SEA](https://nodejs.org/api/single-executable-applications.html), [How to compile JavaScript into a single executable](https://flaviocopes.com/javascript-single-executable/) (7 Oct 2026, one article)
- Bun documents `codesign` with a Developer ID, and recommends an entitlements plist with `allow-jit`, `allow-unsigned-executable-memory`, `disable-executable-page-protection`, `allow-dyld-environment-variables`, and `disable-library-validation`. “Codesign support requires Bun v1.2.4 or newer.” The fetched page does not run `notarytool` or staple a ticket. — [Bun single-file executable](https://bun.com/docs/compiler/executables)
- Deno compile “will be signed using an ad-hoc signature” equivalent to `codesign -s -`. A Developer ID can be applied afterwards with `codesign -s`. The page says to “refer to the official documentation” for notarization; it does not notarize. Windows: `signtool sign /fd SHA256`. — [deno compile](https://docs.deno.com/runtime/reference/cli/compile/)
- The same October 2026 article says SmartScreen warns before an unsigned downloaded `.exe` is run. — [How to compile JavaScript into a single executable](https://flaviocopes.com/javascript-single-executable/)
- Community MCP packaging guides say clients launch servers with `npx` (npm `bin` plus `#!/usr/bin/env node`) or `uvx` (a PyPI `[project.scripts]` entry). Both download the package on first use. — [Packaging an MCP server for npm and PyPI](https://connector.zone/guides/packaging-an-mcp-server-for-npm-and-pypi/), [Packaging an MCP Server So Someone Can Run It With One Command](https://glitchdata.com/articles/packaging-an-mcp-server-so-someone-can-run-it-with-one-command)
- Microsoft’s MCP npm layout is a wrapper `index.js` plus optional per-platform packages. “Each compiling to > 70MB.” The wrapper is what `npx` runs; the platform package then execs the native binary. One product ADR in that pattern still assumes “the user has Node + `npx`.” — [wrapperBinariesArchitecture.md](https://github.com/microsoft/mcp/blob/main/eng/npm/wrapperBinariesArchitecture.md), [Azure MCP npm README](https://github.com/azure/azure-mcp/blob/main/eng/npm/README.md), [mssql-mcp ADR 0028](https://github.com/codegiveness/mssql-mcp/blob/main/docs/adr/0028-binary-delivery-via-optional-dependencies-and-shim-self-heal.md)

### Inferences

- “No runtime preinstalled” splits into two shapes. Native toolchains (Go with cgo off, Rust musl, Zig, C/C++) ship machine code and a small runtime of their own. JS “compile” ships a copy of Bun, Deno, or Node. Both can be one file. Only the first shape stays in the 1 MB range for a trivial program.
- Bun’s musl target, on the one measurement above, is dynamically linked to musl. That runs on Alpine. It is not a scratch/static binary the way `CGO_ENABLED=0` Go or Rust musl was in the Go/Rust blog’s `file` output.
- Node SEA’s own docs, as fetched, do not cover macOS x64 or Alpine as supported test platforms. Deno’s target table covers macOS x64 but only glibc Linux triples. Bun’s target table is the only JS option in these docs that lists both musl and macOS x64.
- Ad-hoc codesign makes a mutated Mach-O runnable. It is not Apple notarization. None of the compiler docs fetched here perform notarization. A plugin downloaded by an agent still depends on whatever Gatekeeper policy the user’s macOS applies to quarantined binaries, for every language.
- `npx` / `uvx` avoid a user-created venv, and they fail the offline-after-install constraint on a machine that does not already have the package (and, for uv, often a managed CPython) cached. They are a launch convention, not a shipped payload.

### Gaps

- No measurement in this pass of a real MCP-sized Go, Rust, or Zig binary (SQLite plus a JSON-RPC loop). The 0.3–2 MB figures are trivial programs from one blog and one microbench.
- Zig versions after 0.15.2 were not confirmed. A public git mirror shows a 0.15.2 tag on 2025-10-11. Whether 0.16 had shipped by 5 Dec 2026 was not checked on ziglang.org’s download index.
- Notarization success rates, Developer ID requirements, and 2026 Gatekeeper behavior for unsigned CLI binaries were not re-read from Apple’s notarization docs. The compiler pages defer to Apple or stop at `codesign`.
- No official MCP SDK page in this pass says “ship a Go binary” or “ship a Node SEA.” The absence is “not found in the packaging guides that search returned,” not a proof that no SDK recommends it.

## Cold start and binary size for a small CLI

### Takeaway

For a process an agent spawns often, the gap that shows up in measurements is native hello-world at about a tenth of a millisecond, Bun/Node hello-world at about 5–40 ms, a large Bun CLI at about 0.5–1 s even after bytecode profile-guided layout, and Python onefile at hundreds of milliseconds to tens of seconds because it unpacks on every launch. JS single-file executables are on the order of the embedded runtime, roughly 60–110 MB for a hello world in the Bun measurements, not the sub-megabyte native floor.

### Cited Findings

- Bun 1.4 blog, `hello.js` (this is the runtime starting a script, not a cited `--compile` timing): Windows startup 15.5 ms (Bun 1.4) vs 40.1 ms (Node.js 26); Linux 5.1 ms vs 27.2 ms. Peak memory on Linux 14.6 MB vs 44.5 MB. — [Bun 1.4](https://bun.com/blog/bun-v1.4)
- Bun’s compile docs: in “one large CLI application,” bytecode profile-guided ordering (`--bytecode` plus `--bytecode-order`) cut cold start from 1.0 s to 0.53 s and startup memory by 40 MB. The application is not named. `--bytecode` “moves that parsing work from runtime to bundle time.” — [Bun single-file executable](https://bun.com/docs/compiler/executables)
- The same Bun 1.4 post’s **runtime** binary sizes are 61–85 MB depending on OS (table in the previous section). The November 2026 hello-world `--compile` sizes are 85–110 MB. — [Bun 1.4](https://bun.com/blog/bun-v1.4), [neko-note](https://neko-note.org/bun-build-compile/)
- An October 2026 article states the general mechanism and a range, not a table this pass verified line by line: JS “compile” “take[s] a copy of the runtime” and “a 23-line program becomes a 60 to 150 MB executable”; the same program in Rust was 446 KB on that author’s machine. — [How to compile JavaScript into a single executable](https://flaviocopes.com/javascript-single-executable/) (one article; the per-tool split was not in the fetched excerpt)
- Go/Rust stripped trivial-program sizes from the blog cited above: about 1.5–1.6 MB (Go) and 0.34–0.44 MB (Rust). — [Deployment and binary size](https://hackingwithrust.com/projects/rust-vs-go/deployment-and-binary-size/)
- `c-musl` hello world, one bench: mean 118 µs, 7,112 bytes. `zig-raw`: mean 115 µs, 1,312 bytes. — [aca/helloworld-benchmark](https://github.com/aca/helloworld-benchmark)
- PyInstaller and Nuitka onefile unpack on every launch. One macOS 26.5 / Apple silicon / Python 3.13.1 measurement (one blog): a stdlib script’s onefile later launches were in a “3–9 s” band; a pandas script’s onefile later launches were 35.37 s median (PyInstaller, 35.9 MB) and 32.45 s median (Nuitka, 22.6 MB). The same pandas programs as a directory: PyInstaller onedir later launches 0.21 s median (folder 80.6 MB, 384 files; first launch 50.57 s, which the author ties partly to a matplotlib font-cache hook), Nuitka standalone 0.16 s median (folder 100.2 MB). The author says the seconds are that machine’s and the unpack-every-time mechanism was not retested on other OSes. — [PyInstaller vs Nuitka vs cx_Freeze](https://www.runcell.dev/blog/pyinstaller-vs-nuitka-benchmark) (one blog)
- Real Python’s Nuitka `wordcount.py` on one Windows machine: standalone distribution ~12.7 MB and median total runtime 49.68 ms; onefile ~4.26 MB and 349.68 ms. They attribute the gap to unpacking, and they say a tool “invoked repeatedly” is the case for the folder layout. — [Nuitka: Compile Python Into a Standalone Executable](https://realpython.com/nuitka/) (one tutorial’s measurement, not a suite)

### Inferences

- An MCP stdio server’s cold start is the runtime plus imports, not the hello-world floor. The only “large CLI” number in official docs here is Bun’s 1.0 s → 0.53 s. Native languages have no equivalent official number for an MCP-sized program in this pass. Sub-millisecond hello worlds only show that the language runtime itself is not the 5–40 ms JS engine.
- Python onefile is a bad shape for a process that is spawned often: the unpack cost is paid every time, and on the macOS blog it dominated. A onedir/standalone folder avoids that and is still “no Python install,” at the cost of shipping a directory (tens to about 100 MB in those measurements).
- Embedding Bun or Node costs tens of megabytes once per download. That cost is paid at plugin install, not on each spawn. Spawn cost is the engine startup in the tables above.

### Gaps

- No timed `--compile` / SEA / `deno compile` hello world from an official benchmark. Bun’s 5.1 ms and 15.5 ms figures are `hello.js` under the runtime.
- No startup numbers for Go, Rust, or Zig programs that open SQLite and speak MCP. Do not treat 115 µs as an MCP server.
- Node SEA binary size was not measured in a primary table this pass. The 60–150 MB sentence is one article’s range for JS compilers as a class.

## Cross-compilation in 2026

### Takeaway

Go still cross-compiles with `GOOS` and `GOARCH`, and cgo stays off unless you opt in and supply a C compiler. Rust cross-compiles per target triple; fully static Linux is the musl target plus a linker setting, and glibc targets want a cross C toolchain or Zig as the linker. Zig’s own cross-compile, including picking a glibc version, is a documented 0.15 feature and is also what people use to cross-compile cgo. Bun and Deno cross-compile JS bundles by downloading the target runtime. Node can inject a blob into another platform’s `node` binary, with snapshot and code-cache forced off. PyInstaller does not cross-compile.

### Cited Findings

- cgo defaults off for cross builds; set `CC` to a cross compiler when turning it on. — [cmd/cgo](https://pkg.go.dev/cmd/cgo)
- The Go/Rust blog’s recipe for a static Linux Go binary is `GOOS=linux GOARCH=amd64 CGO_ENABLED=0` plus `-ldflags "-s -w"`. For Rust, `cargo build --release --target x86_64-unknown-linux-musl` with `linker = "rust-lld"` in `.cargo/config.toml`. The post says Go needs no extra linker for the targets it tried, including Windows, “two env vars away.” — [Deployment and binary size](https://hackingwithrust.com/projects/rust-vs-go/deployment-and-binary-size/) (one blog, toolchains rustc 1.99.0 and go 1.27.3)
- A Microsoft Rust training page documents `cargo zigbuild --target aarch64-unknown-linux-gnu.2.28` and `--target x86_64-unknown-linux-musl`, and says the `.2.17` / version suffix is a Zig extension so the binary uses that glibc symbol version. It also says musl static binaries are larger by “~5–15 MB,” lack full `nsswitch` DNS (no mDNS), and cannot `dlopen()`. That size delta is the page’s claim, not a measurement reproduced here. — [Cross-Compilation — Rust Engineering Practices](https://microsoft.github.io/RustTraining/engineering-book/ch02-cross-compilation-one-source-many-target.html)
- GoReleaser’s Zig+cgo example: `CGO_ENABLED=1 GOOS=linux GOARCH=amd64 CC="zig cc -target x86_64-linux"`. It restates that cgo is off by default when cross-compiling. — [goreleaser/example-zig-cgo](https://github.com/goreleaser/example-zig-cgo/)
- Zig 0.15.1: cross glibc up to 2.42; bundled glibc is dynamic only. — [Zig 0.15.1 release notes](https://ziglang.org/download/0.15.1/release-notes.html)
- Bun `--target` values match the OS/arch/libc table in the first section, from the host, without a per-target C toolchain in the docs. Windows icon, version, publisher, and description flags “can’t be used when cross-compiling because they depend on Windows APIs.” `hideConsole` is the exception. A July 2025 PR that claimed cross-compiled Windows resources was closed in February 2026 for 90 days of inactivity; the current docs still say those flags do not work when cross-compiling, so that closed PR is not evidence the limitation is gone. — [Bun single-file executable](https://bun.com/docs/compiler/executables), [oven-sh/bun#21505](https://github.com/oven-sh/bun/pull/21505)
- Bun’s experimental AOT mode (`bun compile`, described as `bun build --compile --aot`) “builds for the platform you build on.” The compiler overview marks `bun build --compile` stable and `bun compile` experimental. A November 2026 PR discussion says `--aot` refuses `--target`. — [Bun compiler](https://bun.com/docs/compiler), [oven-sh/bun#48146](https://github.com/oven-sh/bun/pull/48146)
- Deno: “cross compiling to all targets regardless of the host platform,” by fetching that target’s `denort`. Targets listed above. No musl triple on the fetched page. — [deno compile](https://docs.deno.com/runtime/reference/cli/compile/)
- Node SEA: cross-building (the docs’ example is a `linux-x64` SEA produced on `darwin-arm64`) requires `useCodeCache` and `useSnapshot` false, “or the generated executable might crash on startup.” The `executable` field can point at a `node` binary; the blob’s Node version must match the binary it is injected into. — [Node SEA](https://nodejs.org/api/single-executable-applications.html)
- `vercel/pkg` “was archived in January 2024 and no longer receives updates.” The maintained fork’s own docs (`@yao-pkg/pkg`, example version `^6.15.0`) say it targets Node 22 and 24, can cross-compile, and has a `--sea` mode on stock Node. That is the fork’s claim. Node’s own SEA page does not mention pkg. — [Migration from vercel/pkg](https://yao-pkg.github.io/pkg/guide/migration), [SEA vs Standard](https://yao-pkg.github.io/pkg/guide/sea-vs-standard)
- PyInstaller must be run on the target OS and word size. — [PyInstaller operating mode](https://www.pyinstaller.org/en/stable/operating-mode.html)

### Inferences

- For a plugin matrix of Windows x64, macOS arm64, macOS x64, Linux glibc x64/arm64, and Linux musl x64/arm64, Go with cgo off is the smallest build-system story in these sources. Rust matches it for musl if the crates stay in pure Rust; a C library (SQLite bundled, tree-sitter) pulls the build back toward a C cross compiler or `zig cc`.
- JS cross-compile is “download the runtime for that OS,” which is a network step on the **build** machine. Deno says later compiles are offline. Bun’s docs describe the targets but this pass did not quote a cache/offline guarantee from the official page (the October 2026 article says Bun downloads each target runtime once and caches it; that sentence is one article).
- Anything that needs cgo, a `.node` addon, or Nuitka/PyInstaller is easiest to build **on** each OS, or with Zig/a sysroot, not with a single `GOOS=` line.

### Gaps

- Whether Bun’s cross `denort`-style runtime download is cached and offline on the second build was not confirmed from bun.com in this pass, only from the October 2026 article.
- cargo-zigbuild and Zig 0.15 were not run. The glibc-version suffix is documented on the Microsoft training page and in Zig’s notes, not re-tested here.
- Nuitka’s cross-compile support was not confirmed from Nuitka’s docs in this pass. Only PyInstaller’s “build on the target OS” rule was read from official docs.

## Bun

### Takeaway

Bun is not a language. The language is JavaScript or TypeScript. Bun is a runtime and a compiler toolchain. `bun build --compile` is the stable way to emit one executable, and that executable contains a copy of the Bun runtime plus bundled JS, not a machine-code translation of the program. Windows x64 and arm64 are documented targets. Native addons are the sharp edge: a literal `require("./addon.node")` can be embedded; packages that find their `.node` at runtime (`bindings`, `node-gyp-build`), including `better-sqlite3` in an open November 2026 bug, still bake the build machine’s path. Node compatibility is wide and not complete, and Bun’s own pages disagree in strength.

### Cited Findings

- “Bun's bundler implements a `--compile` flag for generating a standalone binary from a TypeScript or JavaScript file.” The compiler overview title is “Turn a TypeScript or JavaScript program into one executable file.” — [Bun single-file executable](https://bun.com/docs/compiler/executables), [Bun compiler](https://bun.com/docs/compiler)
- Two modes on the compiler page: `bun build --compile` “holds your bundled JavaScript” and “runs with the JIT, like `bun run`.” `bun compile` (AOT) “holds machine code,” “runs without a JIT,” is experimental, and builds for the host only. “A tiny program uses about as much [memory] as without AoT.” — [Bun compiler](https://bun.com/docs/compiler)
- “All built-in Bun and Node.js APIs are supported” inside a `--compile` executable, including `bun:sqlite`. An embedded SQLite file (`type: "sqlite", embed: "true"`) “is read-write” and “stored in memory,” and “all changes are lost when the executable exits.” — [Bun single-file executable](https://bun.com/docs/compiler/executables)
- You can embed a `.node` file if it is `require`d by path. “If you're using `@mapbox/node-pre-gyp` or similar tools, require the `.node` file directly, or it won't bundle correctly.” — [Bun single-file executable](https://bun.com/docs/compiler/executables)
- Bun implements Node-API itself: “most existing Node-API extensions work with Bun out of the box,” and `require("./file.node")` works in the runtime. — [Node-API, Bun docs](https://bun.com/docs/runtime/node-api)
- Open bug, Bun 1.4.4 and 1.4.2, filed 2026-11-07: `bun build --compile` of a program that imports `argon2` or `better-sqlite3` runs on the build machine and fails elsewhere, because `node-gyp-build` / `bindings` resolve a path under the build machine’s `node_modules`. The `better-sqlite3` error quoted is `Cannot find module '/abs/path/on/build/machine/node_modules/better-sqlite3/build/Release/better_sqlite3.node'`. The reporter’s workaround is a build plugin that rewrites the loader to a static `require` of the `.node` file. — [oven-sh/bun#48126](https://github.com/oven-sh/bun/issues/48126)
- A PR that would warn when a native addon is not embedded was closed (updated 2026-11-26). Its writeup says `--compile` without `--aot` embeds a `.node` only when a string literal names it, and that `--aot --asset node_modules/.../prebuilds` worked for `node-gyp-build` on that branch while `bindings` still did not see the embedded copy. This pass did not confirm the PR was merged. — [oven-sh/bun#48146](https://github.com/oven-sh/bun/pull/48146)
- An earlier PR (closed, updated 2026-08-13) describes teaching the bundler to resolve `require('bindings')('name')` to the built `.node` for packages shaped like `better-sqlite3`. The November bug says `better-sqlite3` still failed on 1.4.4, so that PR did not finish the problem for the versions in the bug. — [oven-sh/bun#35642](https://github.com/oven-sh/bun/pull/35642), [oven-sh/bun#48126](https://github.com/oven-sh/bun/issues/48126)
- Bun 1.4 blog: “Bun is designed to be a drop-in replacement for Node.js” and “is not 100% compatible with Node.js yet.” It added 1,517 tests from Node’s suite. Pass rates it states: `node:http`, `node:fs`, `node:cluster`, `node:timers`, `node:zlib`, `node:vm`, and `node:stream` pass 97% of Node’s own tests; `node:quic` 99%; `node:events`, `node:trace_events`, and `node:sqlite` 100%. — [Bun 1.4](https://bun.com/blog/bun-v1.4)
- That 97–100% claim contradicts, in tone, the compile doc’s “all built-in Bun and Node.js APIs are supported.” Both are Bun’s pages. The blog is the one that publishes failures. The AOT compatibility page says most programs match `bun run`, then lists differences: built-in objects are read-only, dynamic `import()` only finds what the build saw, there are no module-loader hooks, files read from disk must be passed with `--asset`, and some flags are missing. It says AOT is experimental. — [Bun compiler compatibility](https://bun.com/docs/compiler/compatibility), [Bun single-file executable](https://bun.com/docs/compiler/executables)
- Windows targets `bun-windows-x64` and `bun-windows-arm64` are in the official target table. Cross-compiling cannot set icon, version, publisher, title, description, or copyright. — [Bun single-file executable](https://bun.com/docs/compiler/executables)
- Sourcemaps: `--sourcemap` embeds a zstd sourcemap “so that errors & stacktraces point to their original locations.” — [Bun single-file executable](https://bun.com/docs/compiler/executables)

### Inferences

- For an MCP server whose SQLite store must survive process exit, Bun’s embedded-database feature is the wrong store: the docs say mutations die with the process. `bun:sqlite` pointed at a normal filesystem path is the feature the compile docs say is supported; `better-sqlite3` is the feature the November 2026 bug says does not survive leaving the build machine.
- A plugin that is plain TypeScript plus Bun built-ins is in the path the compile docs call supported. A plugin that depends on the native npm ecosystem (`sharp`, `argon2`, `better-sqlite3`, anything `bindings` / `node-gyp-build`) is not a single-file guarantee until the addon is required by a literal path or an equivalent plugin rewrite.
- JIT entitlements on macOS are part of shipping the default `--compile` binary, because that mode “runs with the JIT.” AOT would change that requirement and, per the docs, gives up cross-compile.

### Gaps

- No systematic 2026 report of which MCP TypeScript SDK APIs fail under Bun. The 97% figures are Node’s own core-module tests, not MCP.
- Windows “quality” beyond the target table and the metadata limitation was not measured (no bug-count sampling, no SmartScreen run).
- Whether #35642 landed in a release after the 1.4.4 failure was not resolved. The open bug is the later data point.

## Node.js SEA, pkg, and “does the user need Node?”

### Takeaway

A Node SEA executable **is** a Node binary with a script blob inside. The user does not need a separate Node install to run it. They do need Node only if the launch path is `npx` or `#!/usr/bin/env node`. SEA on the v26.14.0 docs is still stability 1.1. It does not bundle `node_modules` for you. Native addons cannot be `dlopen`ed from the virtual file system; they have to be written to a real temp file first. `vercel/pkg` is archived; a fork continues it. macOS x64 and Alpine are outside the platforms Node says it tests.

### Cited Findings

- SEA runs on machines without Node installed, by executing an injected blob inside the `node` binary. If no blob is present, that same binary “operates as it normally does.” — [Node SEA](https://nodejs.org/api/single-executable-applications.html)
- Without a bundler, “module loading does not read from the file system” in the injected script. `require` and `import` can load built-ins only, unless you bundle to one file, or turn on `useVfs` and ship assets. The October 2026 walkthrough shows an unbundled `import` of `picocolors` failing with `ERR_UNKNOWN_BUILTIN_MODULE`, then bundling with esbuild. It also says `--build-sea` needs Node.js 25.5 or later. — [Node SEA](https://nodejs.org/api/single-executable-applications.html), [How to compile JavaScript into a single executable](https://flaviocopes.com/javascript-single-executable/)
- `useVfs` (stability 1.0 — “Early development” on the same page) can serve bundled assets and `node_modules` lookups confined to the mount. “Native addons (`.node` files) cannot be loaded directly from the VFS because `process.dlopen()` requires files on the real file system.” The documented approach is to write the asset to a temp file and `dlopen` that. A known caveat: postject run in a Linux arm64 Docker container can produce an ELF that crashes on `dlopen`. — [Node SEA](https://nodejs.org/api/single-executable-applications.html)
- CI coverage limits: Windows; macOS arm64 only; Linux except Alpine; not s390x. — [Node SEA](https://nodejs.org/api/single-executable-applications.html)
- Cross-platform SEA generation must disable `useCodeCache` and `useSnapshot`. — [Node SEA](https://nodejs.org/api/single-executable-applications.html)
- `vercel/pkg` archived January 2024. `@yao-pkg/pkg` docs say the fork tracks Node 22 and 24, extracts `.node` files for you, and can emit SEA mode on unmodified Node. Standard (patched Node) vs enhanced SEA is compared on the fork’s site; they say enhanced SEA cross-compile works and standard-mode cross-compile is “broken on Node 22.” — [Migration from vercel/pkg](https://yao-pkg.github.io/pkg/guide/migration), [pkg home](https://yao-pkg.github.io/pkg/), [SEA vs Standard](https://yao-pkg.github.io/pkg/guide/sea-vs-standard)
- The common MCP npm path still needs Node: the `bin` file’s shebang is `#!/usr/bin/env node`, and `npx` is what downloads and runs it. — [Packaging an MCP server for npm and PyPI](https://connector.zone/guides/packaging-an-mcp-server-for-npm-and-pypi/)

### Inferences

- SEA removes “install Node” for the end user only after someone has produced the per-OS binary. It does not remove Node from the build, and it does not remove a bundler step. Compared with `bun build --compile`, the official Node path is more assembly (bundle, config JSON, `--build-sea`, codesign on macOS) and, in the v26 docs, a narrower tested platform set.
- Choosing `npx` because the MCP guides show it reintroduces a Node install and a network fetch. That is a different product from shipping the SEA file inside the plugin.
- pkg is not the 2023 Vercel tool anymore. Treating `pkg` as unmaintained is stale; treating `vercel/pkg` as maintained is also stale. The live project is the fork, and it is not Node’s own feature.

### Gaps

- No measurement of SEA startup versus `node script.js` for a small CLI.
- No confirmation that macOS x64 SEA is impossible rather than untested. The docs say “not currently supported” and also say the cause is missing generation tooling.
- The fork’s Node 22/24 support and “native addons work” claim was not checked against a release artifact.

## C++

### Takeaway

C++ is justified when the program is mostly C libraries you would otherwise wrap, and when the binary must start like the C hello world in the microbench (about 0.1 ms, a few kilobytes for a trivial static musl binary). The cost, in the sources that describe shipping, is that you own the linker: three OS toolchains, glibc symbol versions, no equivalent of `go build` with a module proxy, and no MCP distribution story that turned up next to the npm/PyPI guides. SQLite itself is not the missing piece; it is a C amalgamation. The missing piece is everything around it.

### Cited Findings

- Static musl C hello world in one bench: mean 118 µs, 7,112 bytes, 5 syscalls. — [aca/helloworld-benchmark](https://github.com/aca/helloworld-benchmark)
- Zig’s 0.15.1 notes say statically linking glibc “is not generally a good idea” because some glibc features “internally require dynamic linking (for things such as NSS and `iconv`).” Cross-compiles that use Zig’s bundled glibc only get dynamic glibc. — [Zig 0.15.1 release notes](https://ziglang.org/download/0.15.1/release-notes.html)
- A Go-with-cgo writeup (February 2025) states the practical version of the same issue: cgo “makes your binary dynamically-linked” against a C runtime, “usually glibc,” and any extra `lib*.so` has to be on the target or also statically archived. The author used musl and `zig cc` to get `ldd` to report “not a dynamic executable,” and was unsure the musl trade was worth it. — [Static-linked CGO binaries using musl and Zig](https://flowerinthenight.com/blog/2025-02-15-cgo-static-linked-bin-musl/) (one blog)
- Rust training notes the same split for people leaving C++-style linking: dynamic glibc is smaller and has full NSS; static musl runs “anywhere on Linux” and drops `dlopen` and full DNS switch. — [Cross-Compilation — Rust Engineering Practices](https://microsoft.github.io/RustTraining/engineering-book/ch02-cross-compilation-one-source-many-target.html)
- MinGW-linked cross binaries show up as Windows Defender false positives in a Rust CI issue (2024, comments into 2025): “any rust program cross-compiled on alpine linux linked using mingw-w64” reproduced a detection, and the comment points at the same class of detection for compiled C executables. — [rust-build/rust-build.action#89](https://github.com/rust-build/rust-build.action/issues/89)

### Inferences

- For a stdio MCP server, C++ does not remove work that Go or Rust already have libraries for (CLI flags, JSON, HTTP is irrelevant, SQLite, process spawn). It removes the FFI boundary if the hot code is tree-sitter or SQLite and the team is willing to write the MCP framing in C++. Nothing in the MCP packaging sources shows that as the path agents currently launch.
- ABI pain is the glibc version floor on Linux, MSVC versus MinGW on Windows (MinGW is the one tied to Defender reports in the issue above), and macOS deployment target plus signing. Zig as `zig c++` is the 2026 shortcut those sources actually use, and it still leaves you maintaining C++.

### Gaps

- No official C++ MCP SDK was identified in this pass. That is “search for MCP packaging did not surface one,” not a census of GitHub.
- No size or startup figure for a C++ program larger than hello world.

## Python without a user-managed virtual environment

### Takeaway

uv is one Rust binary and can install CPython for the user, but the first `uv tool` / `uvx` on a clean offline machine fails unless a managed Python and the package are already cached or mirrored. pipx, by default, still needs a Python on `PATH`. shiv and a normal PEX always need one. PyInstaller, Nuitka standalone/onefile, and `pex --scie eager` are the options that actually remove “install Python 3.11 and make a venv” for a non-developer. python-build-standalone is the interpreter those tools embed or download; it is not by itself an application packager. Briefcase is described by a secondary article as producing native installers, and this pass did not read BeeWare’s docs.

### Cited Findings

- uv standalone install is a script or a direct binary download, not a venv. The docs also show `pipx install uv` and `pip install uv` as alternatives. Example version pinned in the install URL at fetch time: `0.13.13`. That shows the installer is versioned; it is not a claim that 0.13.13 was the newest release on 5 Dec 2026. — [uv installation](https://docs.astral.sh/uv/getting-started/installation/)
- “By default, Python versions are automatically downloaded as needed.” uv prefers a managed install over a system one but “system Python installations are still preferred over downloading a managed Python version.” `UV_OFFLINE` disables the network. `UV_PYTHON_INSTALL_MIRROR` can be `file://`. — [Python versions](https://docs.astral.sh/uv/concepts/python-versions/), [uv environment variables](https://docs.astral.sh/uv/reference/environment/)
- Those managed builds are python-build-standalone. “By default, uv will download, install, and use an appropriate distribution if the system does not provide a compatible Python.” — [Running distributions](https://docs.astral.sh/python-build-standalone/running/)
- `uv tool install` puts each tool in its own environment under the uv tools dir and exposes a console script. `uvx` is `uv tool run`: an isolated environment in the cache, recreated if the cache is cleaned. The docs say installing is what you do “if you need the tool to be available to other programs,” and that running with `uvx` is “more appropriate” in most cases. — [uv tools](https://docs.astral.sh/uv/concepts/tools/)
- pipx default `--fetch-python=never` uses a local interpreter or errors. It does not download Python unless the policy is `missing` or `always`. With the uv backend, venvs are created by `uv venv` and still live under pipx’s directories. pipx’s own comparison says both tools “install a Python tool into its own virtual environment.” — [How pipx works](https://pipx.pypa.io/latest/explanation/how-pipx-works.html), [pipx comparisons](https://pipx.pypa.io/stable/explanation/comparisons.html)
- PyInstaller bundles the interpreter. Users “do not need to have Python installed at all.” One-folder: bootloader plus files on disk. One-file: the bootloader extracts and then runs. Build host must match the target OS. — [PyInstaller operating mode](https://www.pyinstaller.org/en/stable/operating-mode.html)
- Nuitka onefile vs standalone startup and size: the Real Python and Runcell measurements in the startup section. Nuitka’s standalone build in the Runcell post compiled Python modules to extension modules or into the executable, but the pandas artifact was still a ~100 MB folder, not a tiny native binary. — [Nuitka tutorial](https://realpython.com/nuitka/), [Runcell benchmark](https://www.runcell.dev/blog/pyinstaller-vs-nuitka-benchmark)
- A secondary  article (not BeeWare’s docs) says Briefcase “produces real platform-native installer formats (MSI on Windows, .app bundle and .pkg on macOS, .deb/.rpm/AppImage on Linux)” and is “best fit for GUI apps.” — [Turn a Python Script Into an .exe](https://codegym.cc/groups/posts/python-script-to-exe) (secondary)
- shiv zipapps use a Python shebang. Plain PEX needs Python on `PATH`. `pex --scie eager` embeds CPython from the standalone builds and is a native executable. — [shiv](https://shiv.readthedocs.io/en/latest/cli-reference.html), [PEX scie](https://docs.pex-tool.org/scie.html)
- python-build-standalone distributions are release tarballs (the uv issue discussion quotes names like `cpython-3.12.4+…-aarch64-apple-darwin-install_only.tar.gz`). uv consumes them; shipping one yourself is shipping a relocatable interpreter directory, then still installing the app into it. — [python-build-standalone](https://docs.astral.sh/python-build-standalone/running/), [astral-sh/uv#8015](https://github.com/astral-sh/uv/issues/8015)

### Inferences

- For a non-developer and a plugin that must run offline after install: PyInstaller onedir, Nuitka standalone, or a PEX scie can be copied in at install time and then run with no network and no Python. uvx cannot, unless the agent’s installer pre-seeds the uv cache and the managed CPython, which is a second packaging format (a cache) rather than one file.
- uv removes “the user creates a venv” and can remove “the user installs Python,” and it does that by creating the venv itself and downloading CPython. That meets a developer-ergonomics reading of the constraint and fails an air-gapped reading.
- pipx without `--fetch-python` does not remove the Python install. With `--fetch-python=missing` it becomes a slower cousin of uv and still needs the network the first time.
- Nuitka does not turn a Python MCP server into a Go-sized binary. The measurements still show a bundled runtime in the tens or hundreds of megabytes once real dependencies are present.

### Gaps

- Briefcase’s current CLI story was not read from BeeWare docs. The GUI-installer description is one secondary article.
- No timed startup for `pex --scie` or for uvx once the cache is warm, versus PyInstaller onedir, on the same program.
- No figure for how large a python-build-standalone `install_only` tarball is in late 2026.

## Operational negatives: glibc, antivirus, signing, crashes

### Takeaway

Fully static Linux binaries are a musl or cgo-off choice; dynamically linking glibc ties you to the glibc version you built against, and statically linking glibc is documented as a bad idea because NSS and iconv want `dlopen`. Windows Defender false positives are documented for unsigned or oddly cross-linked Rust binaries and, in secondary writeups, for the PyInstaller bootloader; this pass did not find a 2025–2026 measurement aimed at Go. Crash readability is a documented feature for Bun sourcemaps and is otherwise not compared in these sources.

### Cited Findings

- Dynamic vs static glibc/musl: Zig 0.15.1 says static native glibc is niche and bundled cross glibc is dynamic only; NSS and `iconv` need dynamic linking. The Rust training page says musl has a basic resolver and no `dlopen`. The February 2025 cgo post says the usual cgo Linux binary needs glibc plus any third `lib*.so`. — [Zig 0.15.1 release notes](https://ziglang.org/download/0.15.1/release-notes.html), [Rust cross-compilation notes](https://microsoft.github.io/RustTraining/engineering-book/ch02-cross-compilation-one-source-many-target.html), [flowerinthenight, Feb 2025](https://flowerinthenight.com/blog/2025-02-15-cgo-static-linked-bin-musl/)
- Rust issue rust-lang/rust#88297 (opened 2021, last comment 2025-10-10, closed): Windows Defender “Trojan:Script/Wacatac.B!ml” on a hello world, reported in the user’s Downloads folder, attributed by the reporter to cloud-delivered protection. A compiler team member could not reproduce it in 2021 beyond a scan popup. The 2025 comment asks to reopen; the maintainer reply is to report the file to the AV vendor, not to the Rust project. This is not a 2026 measurement, and it was never shown to hit every Rust binary. — [rust-lang/rust#88297](https://github.com/rust-lang/rust/issues/88297)
- Cross-compiled Rust Windows binaries (mingw-w64 from Alpine, and a later Windows-built release) were detected by Defender / VirusTotal in rust-build.action#89 (opened Feb 2024, comments through at least Nov 2024; the search snippet’s update time is 2025-02-12). One comment says a locally built binary was clean on VirusTotal and the CI-produced one was not. — [rust-build/rust-build.action#89](https://github.com/rust-build/rust-build.action/issues/89)
- ffsend (Rust, closed March 2024): a commenter reported the static Windows exe had “over 20” VirusTotal positives and the dynamic exe had zero. The maintainer said they did not know why scanners flag the static build and would not chase AV vendors. Stale relative to Dec 2026, and it is one project. — [timvisee/ffsend#164](https://github.com/timvisee/ffsend/issues/164)
- Secondary articles describe PyInstaller false positives as a shared bootloader signature: malware packed with the same bootloader trains heuristics; `--onefile` and UPX make it worse; `--onedir`, a from-source bootloader, and a real code-signing certificate are the mitigations they list. One of them says “don’t pack with UPX.” These are not Microsoft advisories. — [codegym.cc PyInstaller/AV writeup](https://codegym.cc/groups/posts/python-script-to-exe), [pydevtools shipping handbook](https://pydevtools.com/handbook/explanation/how-do-i-ship-a-python-application-to-end-users/)
- Signing facts are in the first section: Node ad-hoc `codesign` and optional `signtool`; Bun Developer ID plus JIT entitlements, no notarization command; Deno ad-hoc by default, `signtool` documented, notarization deferred to Apple; SmartScreen warning on unsigned downloads stated by one Oct 2026 article.
- Bun embeds a sourcemap and resolves it when an error is thrown, so stack traces can point at TypeScript locations. — [Bun single-file executable](https://bun.com/docs/compiler/executables)
- PyInstaller onefile “can fail” if the temp directory is not writable, according to the secondary packaging article. That is a startup failure mode, not a crash dump. — [codegym.cc](https://codegym.cc/groups/posts/python-script-to-exe)

### Inferences

- An offline agent plugin that vendors a static Linux binary avoids “this distro’s glibc is older than the build machine.” The documented price is musl’s resolver and `dlopen` limits, which matter if the plugin loads plugins of its own or does NSS-sensitive networking. An offline local tool that only opens files and SQLite hits less of that.
- Antivirus pain in these sources clusters on unsigned, packed, or cross-linked Windows exe files, especially a bootloader reused by malware (PyInstaller) and static or mingw-linked binaries (Rust issues). Signing is the mitigation the secondary PyInstaller article and the Node/Deno docs both point at. It does not appear to be language-specific beyond “how weird the bytes look.”
- Go is often grouped with Rust in conversation about Defender false positives. This pass did not find a current primary report that supports a Go-specific claim, so none is recorded.

### Gaps

- No 2025–2026 VirusTotal or Defender survey for Go, Bun `--compile`, Node SEA, or Nuitka.
- No comparison of panic/backtrace quality for Go, Rust, C++, or Python onedir versus Bun’s sourcemap behavior.
- glibc minimum versions actually required by current Go, Rust gnu, and Node linux binaries were not looked up from their release CI.

## What the sources imply for an agent plugin payload

These are inferences from the findings above, not a recommendation.

- A payload that is one file copied into the plugin, then spawned with no network, matches Go (cgo off), Rust musl, Zig, C/C++, Bun `--compile`, Deno `deno compile`, Node SEA, PyInstaller/Nuitka artifacts, and PEX scie. It does not match `npx`, `uvx`, default pipx, shiv, or a plain PEX.
- Spawn frequency punishes Python onefile (unpack every time; measured in seconds for non-trivial apps on one Mac) and is comfortable with the Bun/Node hello-world band (about 5–40 ms in Bun’s 1.4 tables) and with native hello worlds (about 0.1 ms, trivial programs only).
- The MCP packaging that search actually found is still “`npx` or `uvx`,” plus at least one vendor (Microsoft / Azure MCP) wrapping >70 MB per-platform binaries in an npm optionalDependency so that `npx` works. That wrapper still needs Node on the machine unless the client is pointed at the raw binary.
- Stale claims to discard: `vercel/pkg` as the current Node packager (archived Jan 2024); “Bun cannot target Windows” (official targets include `bun-windows-x64` and `bun-windows-arm64`); “SEA means the user must have Node” (the SEA binary is the Node binary); “uv means the user has no Python step” without also saying the first run downloads CPython unless the cache or a mirror is already there.

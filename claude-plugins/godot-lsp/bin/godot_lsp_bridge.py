#!/usr/bin/env python3
"""stdio <-> TCP bridge from Claude Code's LSP client to the Godot editor's
GDScript language server (Godot 4: Editor Settings > Network > Language Server,
default 127.0.0.1:6005).

Claude Code runs plugin language servers over stdio only; Godot serves LSP over
TCP from the running editor. This relays Content-Length framed JSON-RPC both
ways, and rewrites the client's "initialize" so rootUri / rootPath /
workspaceFolders point at the nearest project.godot (projects are often nested
inside a larger repo, e.g. repo/Godot/project/).

If no editor is listening, it answers as a minimal no-op server (empty
capabilities) instead of crashing, so Claude Code does not restart-loop; open
the project in the Godot editor and restart Claude Code to get live results.

Optional: GODOT_LSP_AUTOSTART=1 launches a headless editor for the project
(GODOT_BIN, default /Applications/Godot.app/Contents/MacOS/Godot). Off by
default because an editor session may reimport assets / write .uid files.

Env: GODOT_LSP_HOST (127.0.0.1), GODOT_LSP_PORT (6005). Only connects to the
loopback address unless GODOT_LSP_HOST says otherwise. Logs go to stderr.
"""

import json
import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.parse import quote

HOST = os.environ.get("GODOT_LSP_HOST", "127.0.0.1")
PORT = int(os.environ.get("GODOT_LSP_PORT", "6005"))


def log(msg):
    sys.stderr.write("godot-lsp-bridge: %s\n" % msg)
    sys.stderr.flush()


def read_frame(stream):
    """Read one Content-Length framed message (bytes body) or None at EOF."""
    length = None
    while True:
        line = stream.readline()
        if not line:
            return None
        line = line.strip()
        if not line:
            if length is not None:
                break
            continue
        name, _, value = line.decode("ascii", "replace").partition(":")
        if name.lower() == "content-length":
            length = int(value.strip())
    body = b""
    while len(body) < length:
        chunk = stream.read(length - len(body))
        if not chunk:
            return None
        body += chunk
    return body


def frame(body):
    return b"Content-Length: %d\r\n\r\n" % len(body) + body


def find_project(start):
    p = Path(start).resolve()
    for cand in (p, *p.parents):
        if (cand / "project.godot").is_file():
            return cand
    # Nested project below the workspace (repo/Godot/project/project.godot).
    hits = sorted(p.glob("*/project.godot")) + sorted(p.glob("*/*/project.godot"))
    return hits[0].parent if hits else None


def uri(path):
    return "file://" + quote(str(path))


def rewrite_initialize(msg, project):
    params = msg.setdefault("params", {})
    params["rootUri"] = uri(project)
    params["rootPath"] = str(project)
    params["workspaceFolders"] = [{"uri": uri(project), "name": project.name}]
    return msg


def connect(timeout=1.0):
    try:
        return socket.create_connection((HOST, PORT), timeout=timeout)
    except OSError:
        return None


def autostart(project):
    godot = os.environ.get("GODOT_BIN", "/Applications/Godot.app/Contents/MacOS/Godot")
    log("starting headless Godot editor for %s on port %d" % (project, PORT))
    try:
        proc = subprocess.Popen([godot, "--editor", "--headless", "--path", str(project),
                          "--lsp-port", str(PORT)],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
    except OSError as exc:
        log("could not launch Godot (%s): %s" % (godot, exc))
        return None
    for _ in range(120):
        time.sleep(0.5)
        s = connect()
        if s:
            return s
        if proc.poll() is not None:  # exited without opening the port
            log("Godot exited (code %s) before opening the LSP port" % proc.returncode)
            return None
    return None


def stub(stdin, stdout):
    """Minimal LSP server: no capabilities; answers requests, ignores the rest."""
    log("no Godot editor LSP on %s:%d - running as a no-op server" % (HOST, PORT))
    while True:
        body = read_frame(stdin)
        if body is None:
            return
        try:
            msg = json.loads(body)
        except ValueError:
            continue
        method, mid = msg.get("method"), msg.get("id")
        if method == "exit":
            return
        if mid is None:
            continue
        if method == "initialize":
            result = {"capabilities": {}, "serverInfo": {"name": "godot-lsp-bridge (offline)"}}
        else:
            result = None
        stdout.write(frame(json.dumps({"jsonrpc": "2.0", "id": mid, "result": result}).encode()))
        stdout.flush()


def main():
    stdin, stdout = sys.stdin.buffer, sys.stdout.buffer
    workspace = os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    project = find_project(workspace)
    sock = connect()
    if sock is None and project and os.environ.get("GODOT_LSP_AUTOSTART") == "1":
        sock = autostart(project)
    if sock is None:
        stub(stdin, stdout)
        return 0
    sock.settimeout(None)
    sock_r = sock.makefile("rb")
    lock = threading.Lock()

    def server_to_client():
        while True:
            body = read_frame(sock_r)
            if body is None:
                log("Godot closed the connection")
                os._exit(0)
            with lock:
                stdout.write(frame(body))
                stdout.flush()

    threading.Thread(target=server_to_client, daemon=True).start()
    while True:
        body = read_frame(stdin)
        if body is None:
            break
        try:
            msg = json.loads(body)
        except ValueError:
            msg = {}
        method = msg.get("method")
        if method == "initialize" and project is not None:
            body = json.dumps(rewrite_initialize(msg, project)).encode()
        elif method == "shutdown":
            # Godot does not implement shutdown; answer it here.
            with lock:
                stdout.write(frame(json.dumps(
                    {"jsonrpc": "2.0", "id": msg.get("id"), "result": None}).encode()))
                stdout.flush()
            continue
        elif method == "exit":
            break
        try:
            sock.sendall(frame(body))
        except OSError:
            break
    sock.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())

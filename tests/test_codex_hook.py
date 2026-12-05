import io
import json
import signal
import sys
import time

import pytest

from privrepomap import codex
from privrepomap import server


@pytest.mark.skipif(not hasattr(signal, "setitimer"), reason="POSIX launcher")
def test_startup_map_reports_scan_timeout(tmp_path, monkeypatch, capsys):
    root = tmp_path.resolve()
    (root / ".git").mkdir()
    binding = root / "checkout.json"
    binding.write_text(json.dumps(str(root)), encoding="utf-8")
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"cwd": str(root)})))
    monkeypatch.setattr(codex, "SESSION_MAP_SECONDS", 0.01)

    def slow_context(*args, **kwargs):
        time.sleep(1)
        pytest.fail("the startup deadline did not interrupt index reading")

    monkeypatch.setattr(codex, "_startup_context", slow_context)
    codex.session_start(binding)

    output = capsys.readouterr()
    assert "ran out of time" in json.loads(output.out)["systemMessage"]
    assert signal.getitimer(signal.ITIMER_REAL) == (0, 0)


def test_startup_context_reads_existing_index_without_scanning(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    index_dir = root / ".privrepomap"
    index_dir.mkdir()
    import sqlite3

    with sqlite3.connect(index_dir / "index.db") as conn:
        conn.executescript("""
            CREATE TABLE files(id INTEGER, path TEXT, lang TEXT, rank REAL);
            CREATE TABLE symbols(file_id INTEGER, name TEXT, kind TEXT, line INTEGER);
            INSERT INTO files VALUES(1, 'src/main.py', 'python', 1.0);
            INSERT INTO symbols VALUES(1, 'main', 'function', 1);
        """)

    result = codex._startup_context(root)
    context = result["hookSpecificOutput"]["additionalContext"]
    assert "src/main.py: main" in context


def test_request_root_enforces_bound_checkout_and_file_containment(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    root.mkdir()
    (root / ".git").mkdir()
    binding = tmp_path / "checkout.json"
    binding.write_text(json.dumps(str(root.resolve())), encoding="utf-8")
    monkeypatch.setattr(server, "_checkout_file", binding)

    assert server._request_root(str(root)) == root.resolve()
    with pytest.raises(ValueError, match="bound Git checkout"):
        server._request_root(str(tmp_path))
    with pytest.raises(ValueError, match="inside the active Git checkout"):
        server._request_root(str(root), ["../outside.py"])


def test_request_root_rejects_symlink_escape(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    root.mkdir()
    (root / ".git").mkdir()
    outside = tmp_path / "outside.py"
    outside.write_text("print('outside')\n", encoding="utf-8")
    (root / "linked.py").symlink_to(outside)
    binding = tmp_path / "checkout.json"
    binding.write_text(json.dumps(str(root.resolve())), encoding="utf-8")
    monkeypatch.setattr(server, "_checkout_file", binding)

    with pytest.raises(ValueError, match="inside the active Git checkout"):
        server._request_root(str(root), ["linked.py"])

import io
import json
import signal
import sys
import time

import pytest

from privrepomap import codex


@pytest.mark.skipif(not hasattr(signal, "setitimer"), reason="POSIX launcher")
def test_startup_map_reports_scan_timeout(tmp_path, monkeypatch, capsys):
    root = tmp_path.resolve()
    (root / ".git").mkdir()
    binding = root / "checkout.json"
    binding.write_text(json.dumps(str(root)), encoding="utf-8")
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"cwd": str(root)})))
    monkeypatch.setattr(codex, "SESSION_MAP_SECONDS", 0.01)

    def slow_scan(*args, **kwargs):
        time.sleep(1)
        pytest.fail("the startup deadline did not interrupt the scan")

    monkeypatch.setattr(codex, "find_src_files", slow_scan)
    codex.session_start(binding)

    output = capsys.readouterr()
    assert "ran out of time" in json.loads(output.out)["systemMessage"]
    assert signal.getitimer(signal.ITIMER_REAL) == (0, 0)

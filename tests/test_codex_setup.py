"""plugins/reapermap/bin/setup: source selection and the uv branch, with stub tools (no network)."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins" / "reapermap"
SH = shutil.which("sh") or "/bin/sh"


def test_scripts_parse():
    for script in ("setup", "reapermap"):
        subprocess.run([SH, "-n", str(PLUGIN / "bin" / script)], check=True)


def _stub(path: Path, body: str) -> None:
    path.write_text("#!/bin/sh\n" + body)
    path.chmod(0o755)


def _layout(tmp_path: Path, with_checkout: bool) -> Path:
    """Copy the plugin to tmp/repo/plugins/reapermap, optionally beside a pyproject.toml."""
    repo = tmp_path / "repo"
    dst = repo / "plugins" / "reapermap"
    shutil.copytree(PLUGIN, dst)
    (dst / "wheel.sha256").unlink(missing_ok=True)
    if with_checkout:
        shutil.copy(ROOT / "pyproject.toml", repo / "pyproject.toml")
    return dst


def _fake_uv(tmp_path: Path, log: Path) -> Path:
    """A uv stand-in that records argv and fakes the venv the script then calls into."""
    uv = tmp_path / "tools" / "uv"
    uv.parent.mkdir()
    version = (ROOT / "pyproject.toml").read_text().split('version = "', 1)[1].split('"', 1)[0]
    _stub(uv, f'''echo "uv $*" >> "{log}"
if [ "$1" = venv ]; then
    for last; do :; done
    mkdir -p "$last/bin"
    printf '#!/bin/sh\\necho "python $*" >> "{log}"\\n' > "$last/bin/python"
    printf '#!/bin/sh\\necho "fetch $*" >> "{log}"\\n' > "$last/bin/privrepomap-fetch-grammars"
    chmod +x "$last/bin/python" "$last/bin/privrepomap-fetch-grammars"
fi
''')
    assert version
    return uv


def test_uv_branch_installs_checkout_with_hash_locked_deps(tmp_path):
    plugin = _layout(tmp_path, with_checkout=True)
    log = tmp_path / "log.txt"
    uv = _fake_uv(tmp_path, log)
    env = {"PATH": os.environ["PATH"], "HOME": str(tmp_path), "REAPERMAP_UV": str(uv),
           "REAPERMAP_RUNTIME": str(tmp_path / "rt")}
    res = subprocess.run([SH, str(plugin / "bin" / "setup")], env=env,
                         capture_output=True, text=True, timeout=30)
    assert res.returncode == 0, res.stderr
    lines = log.read_text().splitlines()
    assert lines[0].startswith("uv venv ") and "--python 3.13" in lines[0]
    deps = next(line for line in lines if "-r " in line)
    assert "--require-hashes" in deps and "--only-binary :all:" in deps
    pkg = next(line for line in lines if "--no-deps" in line)
    assert pkg.endswith(str(plugin.parent.parent))  # the checkout, not a download
    assert any(line.startswith("fetch ") for line in lines)
    assert "installed from checkout" in res.stdout
    assert not any("urlretrieve" in line for line in lines)


def test_no_source_fails_with_guidance(tmp_path):
    plugin = _layout(tmp_path, with_checkout=False)
    log = tmp_path / "log.txt"
    uv = _fake_uv(tmp_path, log)
    env = {"PATH": os.environ["PATH"], "HOME": str(tmp_path), "REAPERMAP_UV": str(uv),
           "REAPERMAP_RUNTIME": str(tmp_path / "rt")}
    res = subprocess.run([SH, str(plugin / "bin" / "setup")], env=env,
                         capture_output=True, text=True, timeout=30)
    assert res.returncode == 1
    assert "pass a wheel path" in res.stderr
    assert not log.exists()  # nothing was created or installed


def test_mismatched_checkout_version_is_not_used(tmp_path):
    plugin = _layout(tmp_path, with_checkout=True)
    pyproject = plugin.parent.parent / "pyproject.toml"
    pyproject.write_text(pyproject.read_text().replace('version = "', 'version = "9', 1))
    log = tmp_path / "log.txt"
    env = {"PATH": os.environ["PATH"], "HOME": str(tmp_path),
           "REAPERMAP_UV": str(_fake_uv(tmp_path, log)), "REAPERMAP_RUNTIME": str(tmp_path / "rt")}
    res = subprocess.run([SH, str(plugin / "bin" / "setup")], env=env,
                         capture_output=True, text=True, timeout=30)
    assert res.returncode == 1 and "pass a wheel path" in res.stderr



@pytest.mark.parametrize("uname_s,uname_m,arm64,macos,glibc,ldd,ok", [
    ("Darwin", "x86_64", "0", "15.5", "", "", False),   # Intel Mac: no wheel for the 2.2 pack
    ("Darwin", "x86_64", "1", "15.5", "", "", True),    # Apple silicon under Rosetta
    ("Darwin", "arm64", "1", "14.6", "", "", False),    # only a macosx_15_0 wheel
    ("Darwin", "arm64", "1", "26.2", "", "", True),
    ("Linux", "x86_64", "", "", "glibc 2.35", "", False),  # Ubuntu 22.04
    ("Linux", "x86_64", "", "", "glibc 2.39", "", True),   # Ubuntu 24.04
    ("Linux", "aarch64", "", "", "", "musl libc (aarch64)\nVersion 1.2.5", False),
    ("Linux", "x86_64", "", "", "", "ldd (Debian GLIBC 2.41-12) 2.41", True),  # no getconf
])
def test_setup_refuses_platforms_without_a_pack_wheel(tmp_path, uname_s, uname_m, arm64, macos,
                                                      glibc, ldd, ok):
    plugin = _layout(tmp_path, with_checkout=True)
    log = tmp_path / "log.txt"
    uv = _fake_uv(tmp_path, log)
    fake = tmp_path / "fakebin"
    fake.mkdir()
    _stub(fake / "uname", f'[ "$1" = -m ] && echo {uname_m} || echo {uname_s}\n')
    _stub(fake / "sysctl", f'[ -n "{arm64}" ] && echo {arm64} || exit 1\n')
    _stub(fake / "sw_vers", f'[ -n "{macos}" ] && echo {macos} || exit 1\n')
    _stub(fake / "getconf", f'[ -n "{glibc}" ] && echo "{glibc}" || exit 1\n')
    _stub(fake / "ldd", f'[ -n "{ldd}" ] && printf "{ldd}\\n" || exit 1\n')
    env = {"PATH": f"{fake}:{os.environ['PATH']}", "HOME": str(tmp_path),
           "REAPERMAP_UV": str(uv), "REAPERMAP_RUNTIME": str(tmp_path / "rt")}
    res = subprocess.run([SH, str(plugin / "bin" / "setup")], env=env,
                         capture_output=True, text=True, timeout=30)
    if ok:
        assert res.returncode == 0, res.stderr
    else:
        assert res.returncode == 1 and "no wheel for" in res.stderr
        assert not log.exists()  # refused before creating or installing anything
